#!/usr/bin/env python3
"""Public catalog reader and opt-in installer (Python 3.9+, stdlib only).

API errors are NavError(code, message); successful installs return status, id,
skill_name, access, repository, commit and target. Status is preview/installed/already_installed.
No metadata or package content is ever executed. No catalog is cached.

SKILL.md validation reads only top-level name/description: name is a single-line
string; description may also use >-, >, | or |- blocks. Other fields (including
nested metadata) are ignored. Required values never resolve YAML tags, anchors
or aliases; this is intentionally not a complete YAML parser or deserializer.
Limits include tar metadata/padding in the uncompressed budget, and count both
files and directories toward MAX_FILES. Stale locks fail closed; no auto-removal.
"""
import argparse
import base64
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import selectors
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import unicodedata
from urllib.parse import quote
from urllib.error import HTTPError
from urllib.request import Request, ProxyHandler, HTTPRedirectHandler, build_opener

MAX_ARCHIVE_BYTES = 32 * 1024 * 1024
MAX_UNPACKED_BYTES = 128 * 1024 * 1024
MAX_FILES = 10000
MAX_JSON_BYTES = 4 * 1024 * 1024
MAX_SKILL_BYTES = 1024 * 1024
GH_TIMEOUT = 120
RECEIPT = ".member-skill-install.json"
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*", re.ASCII)
SHA = re.compile(r"[0-9a-f]{40}", re.ASCII)
CATALOG_REPOSITORY = "buluslan/skill-lab"
FIELDS = {"id", "access", "repository", "commit", "skill_name"}
CHUNK = 65536


class NavError(Exception):
    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def _text(value):
    return (isinstance(value, str) and bool(value.strip())
            and not any(unicodedata.category(c) in ("Cc", "Cf", "Cs") for c in value))


def _slug(value):
    return isinstance(value, str) and len(value) <= 100 and SLUG.fullmatch(value) is not None


def _repository(value):
    if not isinstance(value, str) or not value.startswith("mbgai-members/") or not _slug(value[14:]):
        raise NavError("INVALID_REPOSITORY", "仓库必须是 mbgai-members 下的安全仓库名，不接受 URL 或 clone 地址。")
    return value[14:]


def _commit(value):
    if not isinstance(value, str) or SHA.fullmatch(value) is None:
        raise NavError("INVALID_COMMIT", "必须使用完整的 40 位小写十六进制 commit SHA。")
    return value


def validate_catalog(obj):
    """Validate the complete machine index; capability prose lives in README."""
    try:
        if (not isinstance(obj, dict) or set(obj) != {"schema_version", "tools"}
                or type(obj["schema_version"]) is not int or obj["schema_version"] != 2
                or not isinstance(obj["tools"], list)):
            raise ValueError
        seen, tools = set(), []
        for item in obj["tools"]:
            if not isinstance(item, dict) or set(item) != FIELDS:
                raise ValueError
            identifier = item["id"]
            if (not _slug(identifier) or identifier in seen or identifier == "bulus-skill-lab"
                    or not _slug(item["skill_name"]) or item["access"] not in ("public", "member")):
                raise ValueError
            owner = "buluslan" if item["access"] == "public" else "mbgai-members"
            if item["repository"] != owner + "/" + identifier or item["repository"] == CATALOG_REPOSITORY:
                raise ValueError
            _commit(item["commit"])
            seen.add(identifier)
            tools.append(dict(item))
        return {"schema_version": 2, "tools": tools}
    except (ValueError, TypeError, NavError):
        raise NavError("INVALID_CATALOG", "目录 schema、字段类型、仓库、SHA 或工具标识不符合约定。") from None


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def _json(data):
    if len(data) > MAX_JSON_BYTES:
        raise ValueError("JSON limit")
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError("nonfinite JSON")))


def _public_repository(value):
    if not isinstance(value, str) or not value.startswith("buluslan/") or not _slug(value[9:]):
        raise NavError("INVALID_REPOSITORY", "公开工具仓库必须是 buluslan 下的安全仓库名。")
    return value[9:]


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, url):
        return None


class PublicGitHub:
    """Anonymous HTTPS only: no gh, token lookup, netrc, cookies or env proxies.

    JSON stays on api.github.com. Only a pinned tarball may redirect once to
    its exact HTTPS codeload repo+SHA path. The optional opener is an HTTP I/O
    boundary for offline callers/tests; it must not add credentials or redirects.
    """
    def __init__(self, opener=None):
        self.opener = opener if opener is not None else build_opener(ProxyHandler({}), _NoRedirect())

    def _request(self, path, output, limit, archive_location=None):
        if not isinstance(path, str):
            raise NavError("INVALID_REPOSITORY", "拒绝非固定公开 API 路径。")
        metadata = re.fullmatch(r"repos/buluslan/([a-z0-9]+(?:-[a-z0-9]+)*)", path)
        source_file = re.fullmatch(r"repos/buluslan/skill-lab/contents/(?:catalog.json|README.md|SKILL.md)\?ref=[0-9a-f]{40}", path)
        source_head = re.fullmatch(r"repos/buluslan/skill-lab/commits/[A-Za-z0-9%._~-]+", path)
        tarball = re.fullmatch(r"repos/buluslan/([a-z0-9]+(?:-[a-z0-9]+)*)/tarball/[0-9a-f]{40}", path)
        # Administrator verification only. The public list/install CLI never
        # calls CI; permit only the exact read-only shapes used by verify_ci.
        pagination = r"per_page=100&page=(?:[1-9]|[1-9][0-9]|10[01])"
        admin_ci = re.fullmatch(
            r"repos/buluslan/[a-z0-9]+(?:-[a-z0-9]+)*/(?:"
            r"commits/[0-9a-f]{40}(?:/(?:check-runs|status)\?" + pagination + r")?"
            r"|actions/workflows\?" + pagination +
            r"|actions/runs\?head_sha=[0-9a-f]{40}&" + pagination + r")", path)
        if not (metadata or source_file or source_head or tarball or admin_ci) or ".." in path:
            raise NavError("INVALID_REPOSITORY", "拒绝非固定公开 API 路径。")
        url = "https://api.github.com/" + path
        deadline, size = time.monotonic() + GH_TIMEOUT, 0
        try:
            for attempt in range(2):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError
                request = Request(url, headers={"Accept": "application/vnd.github+json",
                    "User-Agent": "skill-lab-runtime", "Accept-Encoding": "identity",
                    "X-GitHub-Api-Version": "2022-11-28"}, method="GET")
                try:
                    response = self.opener.open(request, timeout=min(30, remaining))
                except HTTPError as error:
                    try:
                        location = error.headers.get("Location") if error.headers else None
                        if (attempt == 0 and tarball and archive_location is not None
                                and error.code == 302 and location == archive_location):
                            url = location
                            continue
                        raise NavError("GITHUB_ERROR", "匿名 GitHub 请求受阻；请检查公开仓库状态、网络或请求限额。") from None
                    finally:
                        error.close()
                with response:
                    if response.status != 200 or response.headers.get("Content-Encoding", "identity").lower() != "identity":
                        raise NavError("GITHUB_ERROR", "匿名 GitHub 响应状态或编码不符合约定。")
                    # read1 performs at most one underlying read; slow streaming
                    # cannot keep an unbounded buffered read alive indefinitely.
                    read = getattr(response, "read1", response.read)
                    while True:
                        if time.monotonic() >= deadline:
                            raise TimeoutError
                        block = read(min(CHUNK, limit - size + 1))
                        if not block:
                            return
                        size += len(block)
                        if size > limit:
                            raise NavError("SIZE_LIMIT", "GitHub 响应超出允许体积。")
                        output.write(block)
            raise NavError("GITHUB_ERROR", "匿名归档重定向不符合约定。")
        except NavError:
            raise
        except Exception:
            raise NavError("GITHUB_ERROR", "匿名 GitHub 请求失败或超时；未使用凭据或备用身份。") from None

    def read_json(self, path):
        output = io.BytesIO()
        self._request(path, output, MAX_JSON_BYTES)
        try:
            return _json(output.getvalue())
        except (ValueError, UnicodeError, RecursionError):
            raise NavError("GITHUB_ERROR", "GitHub 返回了无效 JSON。") from None

    def archive(self, repository, commit, path):
        _public_repository(repository)
        _commit(commit)
        try:
            with open(path, "xb") as output:
                self._request("repos/{}/tarball/{}".format(repository, commit), output, MAX_ARCHIVE_BYTES,
                    "https://codeload.github.com/{}/legacy.tar.gz/{}".format(repository, commit))
        except OSError:
            raise NavError("ARCHIVE_ERROR", "无法写入下载暂存文件。") from None


class GitHub:
    """Only gh's current identity, fixed github.com hostname, never a shell."""
    def _request(self, path, output, limit):
        if (not _text(path) or not path.startswith("repos/mbgai-members/")
                or ".." in path or "\\" in path or ":" in path):
            raise NavError("INVALID_REPOSITORY", "拒绝非会员仓库的 API 路径。")
        process = None
        try:
            process = subprocess.Popen(
                ["gh", "api", "--hostname", "github.com", path],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, shell=False)
            deadline, size = time.monotonic() + GH_TIMEOUT, 0
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise NavError("GITHUB_ERROR", "GitHub 请求超时。")
                    block = os.read(process.stdout.fileno(), min(CHUNK, limit - size + 1))
                    if not block:
                        break
                    size += len(block)
                    if size > limit:
                        raise NavError("SIZE_LIMIT", "GitHub 响应超出允许体积。")
                    output.write(block)
            if process.wait(timeout=max(0.01, deadline - time.monotonic())) != 0:
                raise NavError("GITHUB_ERROR", "GitHub 读取失败；请检查当前 gh 身份和私库权限。")
        except NavError:
            raise
        except Exception:
            raise NavError("GITHUB_ERROR", "GitHub 读取失败；请检查 gh 可用性、身份和私库权限。") from None
        finally:
            if process is not None:
                if process.poll() is None:
                    process.kill()
                    process.wait()
                if process.stdout is not None:
                    process.stdout.close()

    def read_json(self, path):
        output = io.BytesIO()
        self._request(path, output, MAX_JSON_BYTES)
        try:
            return _json(output.getvalue())
        except (ValueError, UnicodeError, RecursionError):
            raise NavError("GITHUB_ERROR", "GitHub 返回了无效 JSON。") from None

    def archive(self, repository, commit, path):
        _repository(repository)
        _commit(commit)
        try:
            with open(path, "xb") as output:
                self._request("repos/{}/tarball/{}".format(repository, commit), output, MAX_ARCHIVE_BYTES)
        except OSError:
            raise NavError("ARCHIVE_ERROR", "无法写入下载暂存文件。") from None


def _content_bytes(content):
    if (not isinstance(content, dict) or content.get("type") != "file"
            or content.get("encoding") != "base64" or not isinstance(content.get("content"), str)
            or len(content["content"]) > MAX_JSON_BYTES * 2):
        raise ValueError
    # Only GitHub's CR/LF line wrapping is accepted, not arbitrary whitespace.
    encoded = content["content"].replace("\n", "").replace("\r", "")
    raw = base64.b64decode(encoded, validate=True)
    if len(raw) > MAX_JSON_BYTES:
        raise ValueError
    return raw


def read_catalog(public_transport, catalog_repository=CATALOG_REPOSITORY):
    """Pin public default HEAD once; read catalog and original README at that SHA."""
    if catalog_repository != CATALOG_REPOSITORY:
        raise NavError("INVALID_CATALOG_REPOSITORY", "目录源只能是 buluslan/skill-lab 公开仓库。")
    try:
        prefix = "repos/" + catalog_repository
        metadata = public_transport.read_json(prefix)
        if (not isinstance(metadata, dict) or metadata.get("private") is not False
                or metadata.get("full_name") != catalog_repository
                or not _text(metadata.get("default_branch"))
                or ".." in metadata["default_branch"]):
            raise NavError("INVALID_CATALOG_REPOSITORY", "目录库必须是指定公开仓库，且具有有效默认分支。")
        head = public_transport.read_json(prefix + "/commits/" + quote(metadata["default_branch"], safe=""))
        commit = _commit(head["sha"])
        catalog = validate_catalog(_json(_content_bytes(public_transport.read_json(
            prefix + "/contents/catalog.json?ref=" + commit))))
        readme = _content_bytes(public_transport.read_json(
            prefix + "/contents/README.md?ref=" + commit)).decode("utf-8")
        return {"catalog": catalog, "catalog_commit": commit, "readme": readme,
                "membership_guidance": {
                    "origin": "https://members.mbgai.vip",
                    "instructions": "references/membership-flow.md",
                    "message": "已有权限且明确要安装，直接预览目标库；明确续办先查原申请状态。"
                               "仅本人明确申请或确认恢复时启动正式 login；不用旧表或 Beta。"}}
    except NavError:
        raise
    except Exception:
        raise NavError("CATALOG_READ_FAILED", "实时目录或 README 读取解析失败；未使用本地草稿或缓存。") from None


def welcome_text(tools):
    public = sum(item['access'] == 'public' for item in tools)
    return (
        '欢迎来到 bulus Skill Lab\n让 AI 真正参与到你的跨境电商生意中。\n\n'
        '我是由 buluslan（公众号：新西楼.AI）研发的跨境电商 AI 实战助手，'
        '也是「MBG 跨境AI实战圈」的工具与会员服务入口。\n\n'
        '这个品还值得做吗？有点击，为什么不出单？广告费花在哪儿了？每天重复整理报表，能不能省点事？\n\n'
        f'这里有 {len(tools)} 个工具，{public} 个免费、{len(tools) - public} 个会员专享。'
        '说说你卡在哪儿，我帮你挑，用到哪个再装哪个。\n\n'
        '- 🎁 免费体验 AI 工具\n- 🧰 逛逛全部工具\n- 🪐 了解 MBG 跨境AI实战圈\n- 🔑 我已经是会员\n\n'
        '不用拘泥于这些选项，直接跟我聊天就行。'
    )


def _semver(value):
    """Bounded SemVer: compare numeric cores and prereleases, not build labels."""
    if not isinstance(value, str) or len(value) > 128:
        raise ValueError
    number = r"(0|[1-9][0-9]*)"
    match = re.fullmatch(number + r"\." + number + r"\." + number
                         + r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
                         + r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?", value)
    if match is None:
        raise ValueError
    prerelease = tuple(match[4].split('.')) if match[4] else ()
    if any(part.isdigit() and len(part) > 1 and part[0] == '0' for part in prerelease):
        raise ValueError
    return tuple(int(match[index]) for index in (1, 2, 3)), prerelease


def _entry_version(data):
    """Read only this entry's name and metadata.version; never evaluate YAML."""
    if len(data) > MAX_SKILL_BYTES:
        raise ValueError
    lines = data.decode('utf-8').splitlines()
    if not lines or lines[0] != '---':
        raise ValueError
    end = lines.index('---', 1)
    pair = re.compile(r'''([A-Za-z_][A-Za-z_0-9-]*|'(?:[^']|'')*'|"(?:[^"\\]|\\.)*")[ \t]*:[ \t]*(.*)''')
    fields, metadata = {}, None
    for index in range(1, end):
        line = lines[index]
        if not line or line[0].isspace() or line.startswith('#'):
            continue
        match = pair.fullmatch(line)
        if match is None:
            continue
        key = _frontmatter_scalar(match[1])
        if key not in ('name', 'metadata'):
            continue
        if key in fields:
            raise ValueError
        fields[key] = match[2].strip()
        if key == 'metadata':
            metadata = index
    if _frontmatter_scalar(fields.get('name', '')) != 'bulus-skill-lab' or fields.get('metadata') != '':
        raise ValueError
    version, indentation = None, None
    for line in lines[metadata + 1:end]:
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        if not line[0].isspace():
            break
        spaces = len(line) - len(line.lstrip(' '))
        if not spaces or '\t' in line[:spaces + 1]:
            raise ValueError
        if indentation is None:
            indentation = spaces
        if spaces < indentation:
            raise ValueError
        if spaces != indentation:
            continue
        match = pair.fullmatch(line[spaces:])
        if match and _frontmatter_scalar(match[1]) == 'version':
            if version is not None:
                raise ValueError
            version = _frontmatter_scalar(match[2].strip())
    _semver(version)
    return version


def _version_order(local, online):
    left, right = _semver(local), _semver(online)
    if left[0] != right[0]:
        return (left[0] > right[0]) - (left[0] < right[0])
    if not left[1] or not right[1]:
        return (not left[1]) - (not right[1])
    for a, b in zip(left[1], right[1]):
        if a == b:
            continue
        if a.isdigit() and b.isdigit():
            return (int(a) > int(b)) - (int(a) < int(b))
        if a.isdigit() != b.isdigit():
            return -1 if a.isdigit() else 1
        return (a > b) - (a < b)
    return (len(left[1]) > len(right[1])) - (len(left[1]) < len(right[1]))


def check_entry_update(public_transport, catalog_commit, local_skill_path=None):
    """Read-only advisory for this entry, using the catalog's exact official HEAD.

    A matching version is not a file-integrity claim. No business-tool scan,
    package download, updater, authentication or automatic downgrade is involved.
    """
    result = {'status': 'unknown', 'local_version': None, 'online_version': None, 'updated': False}
    try:
        _commit(catalog_commit)
    except NavError:
        result['reason'] = 'invalid_source_commit'
        return result
    try:
        path = local_skill_path if local_skill_path is not None else Path(__file__).resolve().parents[1] / 'SKILL.md'
        with open(path, 'rb') as source:
            local_data = source.read(MAX_SKILL_BYTES + 1)
            result['local_version'] = _entry_version(local_data)
    except Exception:
        pass
    try:
        remote = public_transport.read_json('repos/' + CATALOG_REPOSITORY + '/contents/SKILL.md?ref=' + catalog_commit)
        online_data = _content_bytes(remote)
        result['online_version'] = _entry_version(online_data)
    except Exception:
        result['reason'] = 'online_version_unavailable'
        return result
    if result['local_version'] is None:
        result['reason'] = 'local_version_unavailable'
        return result
    result['same_skill_file'] = local_data == online_data
    order = _version_order(result['local_version'], result['online_version'])
    result['status'] = 'update_available' if order < 0 else 'local_newer' if order > 0 else 'same_version'
    return result


def _identity(path):
    info = os.lstat(path)
    return info.st_dev, info.st_ino


def _hash_file(path):
    digest, size = hashlib.sha256(), 0
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("not regular")
        while True:
            block = source.read(CHUNK)
            if not block:
                break
            size += len(block)
            if size > MAX_UNPACKED_BYTES:
                raise ValueError("file limit")
            digest.update(block)
    return digest.hexdigest(), size


def _snapshot(root):
    files, directories, total = {}, [], 0
    stack = [root]
    while stack:
        directory = stack.pop()
        with os.scandir(directory) as entries:
            for entry in entries:
                relative = Path(entry.path).relative_to(root).as_posix()
                mode = entry.stat(follow_symlinks=False).st_mode
                if stat.S_ISDIR(mode):
                    directories.append(relative)
                    stack.append(Path(entry.path))
                elif stat.S_ISREG(mode):
                    if relative == RECEIPT:
                        continue
                    digest, size = _hash_file(entry.path)
                    files[relative] = digest
                    total += size
                else:
                    raise ValueError("link or special file")
                if len(files) + len(directories) > MAX_FILES or total > MAX_UNPACKED_BYTES:
                    raise ValueError("tree limit")
    return files, sorted(directories)


def _existing(target, item):
    """Return true only for a matching, completely unchanged installation."""
    if not os.path.lexists(target):
        return False
    try:
        if not stat.S_ISDIR(os.lstat(target).st_mode):
            raise ValueError
        receipt_path = target / RECEIPT
        fd = os.open(receipt_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                raise ValueError
            receipt = _json(source.read(MAX_JSON_BYTES + 1))
        if (not isinstance(receipt, dict) or type(receipt.get("schema_version")) is not int
                or receipt["schema_version"] != 1 or receipt.get("repository") != item["repository"]
                or receipt.get("commit") != item["commit"]):
            raise ValueError
        files, directories = _snapshot(target)
        if receipt.get("files") != files or receipt.get("directories") != directories or "SKILL.md" not in files:
            raise ValueError
        _frontmatter(target / "SKILL.md", item["skill_name"])
        return True
    except Exception:
        raise NavError("CONFLICT", "目标已存在，版本、文件或回执不一致（也可能是链接）；不会覆盖。") from None


def _frontmatter_scalar(value):
    """Read one required string scalar; never resolve YAML tags or aliases."""
    if value.startswith('"'):
        value = json.loads(value)
    elif value.startswith("'"):
        if len(value) < 2 or not value.endswith("'"):
            raise ValueError
        inner = value[1:-1]
        if "'" in inner.replace("''", ""):
            raise ValueError
        value = inner.replace("''", "'")
    elif (not value or value[0] in "!&*[]{}|>@`%#,"
          or re.match(r"[-?:](?:\s|$)", value)
          or value.lower() in ("null", "~", "true", "false", "yes", "no", "on", "off")
          or re.fullmatch(r"[-+]?\d+(?:\.\d+)?", value)
          or re.search(r":\s|\s#", value)):
        raise ValueError
    if not _text(value):
        raise ValueError
    return value


def _frontmatter(path, identifier):
    """Check required top-level fields, not a complete YAML document.

    Nonrequired fields (including nested metadata) remain uninterpreted. A
    description block is checked only for nonempty text, not folded/rewritten.
    Quoted top-level keys are recognized so they cannot hide required duplicates.
    """
    try:
        with open(path, "rb") as source:
            data = source.read(MAX_SKILL_BYTES + 1)
        if len(data) > MAX_SKILL_BYTES:
            raise ValueError
        lines = data.decode("utf-8").splitlines()
        if not lines or lines[0] != "---":
            raise ValueError
        end = lines.index("---", 1)
        fields, index = {}, 1
        while index < end:
            line = lines[index]
            index += 1
            if not line.strip() or line[0].isspace() or line.startswith("#"):
                continue
            match = re.fullmatch(r'''(name|description|'(?:[^']|'')*'|"(?:[^"\\]|\\.)*")[ \t]*:[ \t]*(.*)''', line)
            if match is None:
                continue  # Unknown fields are not YAML-deserialized or validated.
            key, value = match[1], match[2].strip()
            if key.startswith('"'):
                key = json.loads(key)
            elif key.startswith("'"):
                key = key[1:-1].replace("''", "'")
            if key not in ("name", "description"):
                continue
            if key in fields:
                raise ValueError
            if key == "description" and re.fullmatch(r"[>|]-?(?:[ \t]+#.*)?", value):
                block, indentation = [], None
                while index < end:
                    content = lines[index]
                    if not content.strip():
                        index += 1
                        continue
                    if not content[0].isspace():
                        break
                    spaces = len(content) - len(content.lstrip(" "))
                    if not spaces or content[spaces:spaces + 1] == "\t":
                        raise ValueError
                    if indentation is None:
                        indentation = spaces
                    if spaces < indentation:
                        raise ValueError
                    text = content[indentation:]
                    if not _text(text):
                        raise ValueError
                    block.append(text)
                    index += 1
                value = " ".join(block)
                if not _text(value):
                    raise ValueError
            else:
                value = _frontmatter_scalar(value)
            fields[key] = value
        if fields.get("name") != identifier or not _text(fields.get("description")):
            raise ValueError
    except (OSError, ValueError, UnicodeError, RecursionError):
        raise NavError("INVALID_SKILL", "根 SKILL.md 必须有与目录 skill_name 相同的单行 name 和非空 description（单行或 >-、>、|、|- 描述块）；必需字段不能重复或使用标签、锚点、别名。") from None


def _unpack(archive_path, raw_dir, stage, identifier):
    info = os.lstat(archive_path)
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_ARCHIVE_BYTES:
        raise NavError("SIZE_LIMIT", "下载包不是普通文件，或压缩体积超限。")
    # Fully bounded decompression also catches gzip corruption and padding bombs.
    raw_path = raw_dir / "archive.tar"
    size = 0
    with gzip.open(archive_path, "rb") as source, open(raw_path, "xb") as output:
        while True:
            block = source.read(min(CHUNK, MAX_UNPACKED_BYTES - size + 1))
            if not block:
                break
            size += len(block)
            if size > MAX_UNPACKED_BYTES:
                raise NavError("SIZE_LIMIT", "包解压体积超限。")
            output.write(block)
    root, seen, spellings, count = None, set(), {}, 0
    with tarfile.open(raw_path, mode="r:") as archive:
        for member in archive:
            count += 1
            if count > MAX_FILES:
                raise NavError("SIZE_LIMIT", "包文件或目录数超限。")
            name = member.name
            if (not _text(name) or name.startswith("/") or "\\" in name
                    or not (member.isfile() or member.isdir()) or member.issparse()):
                raise NavError("UNSAFE_ARCHIVE", "包包含不安全路径、链接或特殊文件。")
            if member.isdir() and name.endswith("/"):
                name = name[:-1]
            parts = name.split("/")
            if (any(p in ("", ".", "..") for p in parts)
                    or any(p.casefold() in (".git", RECEIPT) for p in parts)):
                raise NavError("UNSAFE_ARCHIVE", "包路径包含禁止的路径分量。")
            for depth in range(1, len(parts) + 1):
                prefix = "/".join(parts[:depth])
                key = unicodedata.normalize("NFC", prefix).casefold()
                if key in spellings and spellings[key] != prefix:
                    raise NavError("UNSAFE_ARCHIVE", "包路径含大小写或 Unicode 等价别名。")
                spellings[key] = prefix
            if key in seen:
                raise NavError("UNSAFE_ARCHIVE", "包包含重复路径（含大小写或 Unicode 等价路径）。")
            seen.add(key)
            if root is None:
                root = parts[0]
            if parts[0] != root or (len(parts) == 1 and not member.isdir()):
                raise NavError("UNSAFE_ARCHIVE", "包必须只有一个顶层封装目录。")
            if len(parts) == 1:
                continue
            destination = stage.joinpath(*parts[1:])
            if member.isdir():
                destination.mkdir(parents=True, exist_ok=True, mode=0o755)
            else:
                if member.size < 0 or member.size > MAX_UNPACKED_BYTES:
                    raise NavError("SIZE_LIMIT", "包文件体积超限。")
                destination.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
                extracted = archive.extractfile(member)
                if extracted is None:
                    raise NavError("UNSAFE_ARCHIVE", "包文件无法读取。")
                with extracted as source, open(destination, "xb") as output:
                    os.fchmod(output.fileno(), 0o700 if member.mode & 0o111 else 0o600)
                    remaining = member.size
                    while remaining:
                        block = source.read(min(CHUNK, remaining))
                        if not block:
                            raise NavError("UNSAFE_ARCHIVE", "包文件被截断。")
                        output.write(block)
                        remaining -= len(block)
    files, directories = _snapshot(stage)
    for directory in directories:
        os.chmod(stage / directory, 0o700)
    if "SKILL.md" not in files:
        raise NavError("INVALID_SKILL", "包内缺少根 SKILL.md。")
    _frontmatter(stage / "SKILL.md", identifier)
    return files, directories


def _remove_owned(path, identity, directory=False):
    """Never recursively remove a target, and never remove another inode."""
    try:
        if identity is not None and _identity(path) == identity:
            if directory:
                os.rmdir(path)  # Refuses nonempty directories, including foreign additions.
            else:
                os.unlink(path)
    except OSError:
        pass


def install(catalog, skill_id, skills_dir, fetch_archive, apply=False):
    """Preview is read-only and never invokes fetch_archive; apply is explicit."""
    validated = validate_catalog(catalog)
    item = next((tool for tool in validated["tools"] if tool["id"] == skill_id), None)
    if item is None:
        raise NavError("UNKNOWN_SKILL", "目录中没有这个工具 ID；空目录不能安装。")
    if type(apply) is not bool:
        raise NavError("INVALID_ARGUMENT", "apply 必须是布尔值。")
    if not isinstance(skills_dir, (str, os.PathLike)) or not os.fspath(skills_dir):
        raise NavError("INVALID_ARGUMENT", "必须提供显式 skills_dir。")
    root = Path(os.path.abspath(os.path.expanduser(os.fspath(skills_dir))))
    target = root / item["skill_name"]
    result = {"status": "preview", "id": item["id"], "skill_name": item["skill_name"],
              "access": item["access"], "repository": item["repository"],
              "commit": item["commit"], "target": str(target)}
    lock = root / ("." + item["skill_name"] + ".member-skill.lock")
    lock_identity = placeholder_identity = None
    try:
        if root.is_symlink() or (root.exists() and not root.is_dir()):
            raise NavError("CONFLICT", "安装根目录不能是链接或普通文件。")
        if not apply:
            if _existing(target, item):
                result["status"] = "already_installed"
            return result
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            fd = os.open(lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            raise NavError("CONFLICT", "同一目标有安装锁；不会覆盖或自动清除该锁。") from None
        try:
            info = os.fstat(fd)
            lock_identity = info.st_dev, info.st_ino
        finally:
            os.close(fd)
        if _existing(target, item):
            result["status"] = "already_installed"
            return result
        with tempfile.TemporaryDirectory(prefix=".member-nav-", dir=root) as temporary:
            workspace = Path(temporary)
            download, raw, stage = (workspace / part for part in ("download", "raw", "stage"))
            for directory in (download, raw, stage):
                directory.mkdir(mode=0o700)
            archive = download / "archive.tar.gz"
            try:
                fetch_archive(item["repository"], item["commit"], archive)
            except Exception:
                raise NavError("DOWNLOAD_FAILED", "固定 SHA 的完整包下载失败，安装未完成。") from None
            files, directories = _unpack(archive, raw, stage, item["skill_name"])
            receipt = {"schema_version": 1, "repository": item["repository"], "commit": item["commit"],
                       "files": files, "directories": directories}
            with open(stage / RECEIPT, "x", encoding="utf-8") as output:
                os.fchmod(output.fileno(), 0o600)
                json.dump(receipt, output, ensure_ascii=False, sort_keys=True)
                output.write("\n")
            # mkdir is exclusive; only replace our own still-empty placeholder.
            try:
                target.mkdir()
            except FileExistsError:
                raise NavError("CONFLICT", "安装期间目标被创建；不会覆盖。") from None
            placeholder_identity = _identity(target)
            if target.is_symlink() or any(target.iterdir()) or _identity(target) != placeholder_identity:
                raise NavError("CONFLICT", "安装占位目录已变化；不会覆盖。")
            os.replace(stage, target)
            placeholder_identity = None
        result["status"] = "installed"
        return result
    except NavError:
        raise
    except Exception:
        raise NavError("INSTALL_FAILED", "本地暂存、包检查或原子安装失败；未覆盖已有内容。") from None
    finally:
        _remove_owned(target, placeholder_identity, directory=True)
        _remove_owned(lock, lock_identity)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise NavError("ARGUMENT_ERROR", "命令参数无效；请用 --help 查看必需参数。")


def _validate_expected(args):
    expected = {key: getattr(args, "expected_" + key) for key in
                ("repository", "access", "commit", "skill_name")}
    if args.apply and any(value is None for value in expected.values()):
        raise NavError("ARGUMENT_ERROR", "--apply 必须提供预览中的 expected-repository、expected-access、expected-commit 和 expected-skill-name。")
    try:
        if expected["commit"] is not None:
            _commit(expected["commit"])
        if expected["skill_name"] is not None and not _slug(expected["skill_name"]):
            raise ValueError
        access, repository = expected["access"], expected["repository"]
        if access is not None and access not in ("public", "member"):
            raise ValueError
        if repository is not None:
            if access == "member" or (access is None and repository.startswith("mbgai-members/")):
                _repository(repository)
            else:
                _public_repository(repository)
    except (NavError, ValueError, TypeError):
        raise NavError("ARGUMENT_ERROR", "预期值必须是有效仓库、安全 skill_name、public/member 类型和完整小写 SHA，且仓库 owner 与 access 对应。") from None
    return expected


def _verify_target(transport, item):
    metadata = transport.read_json("repos/" + item["repository"])
    if (not isinstance(metadata, dict) or metadata.get("full_name") != item["repository"]
            or metadata.get("private") is not (item["access"] == "member")):
        raise NavError("INVALID_TARGET_REPOSITORY", "目标仓库实际名称或公开/私有类型与目录不符；安装已阻断。")


def main(argv=None):
    try:
        parser = _Parser(description="匿名读取固定公开目录；install 默认只预览，会员包仅使用当前用户 gh。")
        parser.add_argument("--catalog-repo", default=CATALOG_REPOSITORY, help="唯一目录源 buluslan/skill-lab")
        commands = parser.add_subparsers(dest="command", required=True)
        listing = commands.add_parser("list", help="匿名读取实时目录及原 README")
        installing = commands.add_parser("install", help="预览或显式安装指定 ID")
        for command in (listing, installing):
            command.add_argument("--catalog-repo", default=argparse.SUPPRESS, help="唯一目录源 buluslan/skill-lab")
        installing.add_argument("skill_id")
        installing.add_argument("--skills-dir", required=True)
        installing.add_argument("--apply", action="store_true")
        installing.add_argument("--expected-commit", help="预览确认的完整 commit SHA")
        installing.add_argument("--expected-repository", help="预览确认的 OWNER/REPO")
        installing.add_argument("--expected-access", help="预览确认的 public 或 member")
        installing.add_argument("--expected-skill-name", help="预览确认的实际安装目录及 frontmatter name")
        membership = commands.add_parser("membership", help="本人正式申请与原申请续办（login 会创建或恢复申请）")
        membership.add_argument("action", choices=["login", "owner", "code", "confirm", "submit", "status"])
        membership.add_argument("--state-dir", default=str(Path.home()/".local/state/mbg-formal"))
        membership.add_argument("--confirm-own-binding", action="store_true")
        args = parser.parse_args(argv)
        if args.command == "membership":
            from formal_client import main as membership_main
            options = [args.action, "--state-dir", args.state_dir]
            if args.confirm_own_binding:
                options.append("--confirm-own-binding")
            return membership_main(options)
        if args.catalog_repo != CATALOG_REPOSITORY:
            raise NavError("INVALID_CATALOG_REPOSITORY", "目录源只能是 buluslan/skill-lab 公开仓库。")
        expected = _validate_expected(args) if args.command == "install" else None
        public = PublicGitHub()
        snapshot = read_catalog(public, args.catalog_repo)
        if args.command == "list":
            result = {"status": "ok", **snapshot,
                      "welcome": welcome_text(snapshot["catalog"]["tools"]),
                      "entry_update": check_entry_update(public, snapshot["catalog_commit"])}
        else:
            catalog = snapshot["catalog"]
            item = next((tool for tool in catalog["tools"] if tool["id"] == args.skill_id), None)
            if args.apply and (item is None or any(item[key] != value for key, value in expected.items())):
                raise NavError("CATALOG_CHANGED", "目录中的仓库、访问类型、版本或安装名称已变化（或工具已移除）；请重新预览并确认后再安装。")
            if item is None:
                raise NavError("UNKNOWN_SKILL", "目录中没有这个工具 ID；未请求其他仓库。")
            transport = public if item["access"] == "public" else GitHub()
            _verify_target(transport, item)
            result = install(catalog, args.skill_id, args.skills_dir, transport.archive, apply=args.apply)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except NavError as error:
        print(json.dumps({"status": "error", "error": {"code": error.code, "message": error.message}}, ensure_ascii=False))
        return 1
    except Exception:
        print(json.dumps({"status": "error", "error": {"code": "INTERNAL_ERROR", "message": "操作失败；未输出原始错误或凭据。"}}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
