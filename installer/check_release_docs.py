"""Check the downloads, local links and setup labels before a release. No network or GUI."""
import argparse
import ast
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/elv3n12/DHRSS"
SITE = "https://elv3n12.github.io/DHRSS/"
MAC = "DHRSS-macOS-Apple-Silicon.zip"
WIN = "DHRSS-Windows-x64.zip"
NAS = "DHRSS-Synology-Linux.zip"
DOWNLOADS = {"README.md": (MAC, WIN, NAS), "docs/LINUX.md": (NAS,), "site/index.html": (MAC, WIN)}


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def links(text):
    """The project uses inline Markdown links, HTML href/src and CSS url()."""
    return set(re.findall(r"""(?:\]\(|(?:href|src)=["']|url\(["']?)([^\s"')]+)""", text))


def check_link(name, url):
    if url.startswith(REPO + "/blob/main/"):
        url = url[len(REPO + "/blob/main/"):]
        name = "README.md"
    elif url.startswith(REPO + "#"):
        url = url[len(REPO):]
        name = "README.md"
    parts = urlsplit(url)
    if parts.scheme or parts.netloc:
        return
    path = ROOT / name
    if parts.path:
        path = (path.parent / unquote(parts.path)).resolve()
    if ROOT not in path.parents or not path.is_file():
        return "missing local file"
    if parts.fragment and path.suffix == ".md":
        headings = re.findall(r"^#+\s+(.+)$", path.read_text(encoding="utf-8"), re.M)
        anchors = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
        if unquote(parts.fragment) not in anchors:
            return "missing heading"


class SearchMetadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonicals = []
        self.verified = False
        self.blocked = False
        self.in_body = False

    def handle_starttag(self, tag, attrs):
        if tag == "body":
            self.in_body = True
        if self.in_body:
            return
        fields = dict(attrs)
        if tag == "link" and "canonical" in fields.get("rel", "").lower().split():
            self.canonicals.append(fields.get("href"))
        if tag == "meta":
            name = fields.get("name", "").lower()
            content = fields.get("content", "").strip()
            if name == "google-site-verification" and content:
                self.verified = True
            if name in ("robots", "googlebot") and re.search(r"\b(noindex|none)\b", content, re.I):
                self.blocked = True


def check_search():
    head = SearchMetadata()
    head.feed(read("site/index.html"))
    if head.canonicals != [SITE] or not head.verified or head.blocked:
        yield "site/index.html check canonical URL, Google verification and indexing directives"
    try:
        sitemap = ET.fromstring(read("site/sitemap.xml"))
        ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
        urls = [e.text for e in sitemap.findall(f"{ns}url/{ns}loc")]
        if sitemap.tag != ns + "urlset" or urls != [SITE]:
            yield f"site/sitemap.xml expected only {SITE}"
    except (OSError, ET.ParseError) as error:
        yield f"site/sitemap.xml could not be read ({error})"


def check(tag):
    errors = list(check_search())
    release = REPO + "/releases/"
    for name in (*DOWNLOADS, "site/style.css", "docs/DEMARRAGE.txt", "docs/START_NAS.txt",
                 "docs/COMPATIBILITE.md", "docs/DEVELOPPEMENT.md", "docs/WINDOWS-AUDIO.md"):
        text = read(name)
        urls = links(text)
        if name == "site/index.html":
            if re.findall(r'"softwareVersion"\s*:\s*"([^"]+)"', text) != [tag[1:]]:
                errors.append(f"{name} expected softwareVersion {tag[1:]}")
            for image in re.findall(r'property="og:image"\s+content="([^"]+)"', text):
                if image.startswith(SITE):
                    urls.add(image[len(SITE):])
        for number in re.findall(r"\bBeta (\d+) (?:release notes|requires)\b", text):
            if not tag.endswith("-beta." + number):
                errors.append(f"{name} still refers to Beta {number}")
        required = {release + f"download/{tag}/{asset}" for asset in DOWNLOADS.get(name, ())}
        if name == "README.md":
            required.add(release + "tag/" + tag)
            display = tag[1:].replace("-beta.", " beta ")
            if f"About DHRSS · {display}" not in text:
                errors.append(f"{name} expected menu version {display}")
        for missing in sorted(required - urls):
            errors.append(f"{name} missing {missing}")
        for url in sorted(urls):
            if url.startswith(release):
                if url not in required:
                    errors.append(f"{name} expected {tag} in {url}")
            else:
                problem = check_link(name, url)
                if problem:
                    errors.append(f"{name} {problem} in {url}")

    # Check only the names used to complete setup, independent of surrounding prose.
    setup = ("Network player", "Device name in Spotify", "Spotify Soloist Key", "Activate Service")
    for name in ("README.md", "docs/DEMARRAGE.txt", "bridge/desktop.py", "bridge/mac_preferences.py"):
        text = read(name)
        # A status message containing the old label must not count as a field name.
        if name.endswith(".py"):
            labels = {node.value for node in ast.walk(ast.parse(text))
                      if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        else:
            labels = " ".join(text.split())
        for label in setup:
            if label not in labels:
                errors.append(f"{name} missing setup label {label!r}")
    for name in ("README.md", "docs/LINUX.md", "docs/START_NAS.txt", "docs/DEMARRAGE.txt",
                 "bridge/serveur_musique.py"):
        if "Live 24-bit" not in " ".join(read(name).split()):
            errors.append(f"{name} missing live track label")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="Expected Git tag, including the leading v")
    args = parser.parse_args()
    if not (ROOT / "VERSION").is_file():
        parser.error("VERSION is missing")
    version = read("VERSION").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[\w.-]+)?", version):
        parser.error("VERSION must contain a version without a leading v")
    tag = "v" + version
    if args.tag and args.tag != tag:
        parser.error(f"VERSION implies {tag}, got {args.tag}")
    errors = check(tag)
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Release docs OK for {tag}")


if __name__ == "__main__":
    main()
