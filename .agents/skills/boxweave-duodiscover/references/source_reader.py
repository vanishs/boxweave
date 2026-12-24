"""Read the pinned local DuoDiscover PDF beside its guide. No network access."""
import argparse
import hashlib
import re
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent
PDF = HERE / "duodiscover-original.pdf"
GUIDE = HERE / "duodiscover.md"
SHA256 = "7e2f3b23b12b5673ed51eebc105672b0e9ebc661e6c39293b764b0a55c6bc80b"
LOC = re.compile(r"P(\d+)\.B(\d+)-(\d+)\.W(\d+)-(\d+)")


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def read_pages():
    data = PDF.read_bytes()
    require(hashlib.sha256(data).hexdigest() == SHA256, "PDF revision mismatch")
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        pages = []
        for p in pdf:
            blocks = [b[4] for b in p.get_text("blocks", sort=False)]
            words = p.get_text("words", sort=False)
            require("".join(blocks) == p.get_text(sort=False), f"Text mismatch on {p.number+1}")
            ranges = []
            cursor = 0
            for index in range(len(blocks)):
                start = cursor
                while cursor < len(words) and words[cursor][5] == index:
                    cursor += 1
                require(cursor > start, f"Empty block on {p.number+1}")
                raw = blocks[index]
                if (p.number + 1, index + 1) == (17, 15):
                    # Eq. (1) has encoded braces. The word extractor omits the backspace.
                    require(raw.count("\x08") == 1 and raw.count("\t") == 1, "Check equation (1)")
                    raw = raw.replace("\x08", "")
                joined = "".join(w[4] for w in words[start:cursor])
                require(joined == "".join(raw.split()), f"Word mismatch P{p.number+1} B{index+1}")
                ranges.append((start + 1, cursor))
            require(cursor == len(words), "Unmapped words")
            pages.append((blocks, words, ranges))
    return pages


def reader_display(raw, page):
    """Only the documented, page-specific PDF encoding exceptions."""
    if page == 3:
        raw = raw.replace(" \n", "\\x20\n")
    if page == 17:
        raw = raw.replace("\x08", "{").replace("\t", "}")
    if page in (29, 30):
        raw = raw.replace("푁", "N")
    if page == 31:
        raw = raw.replace("휏", "τ")
    return raw


def check_transcript(pages, guide):
    """Read the checked-in Markdown, never a freshly generated substitute."""
    paper = guide.partition("\n## Paper text\n")[2].partition("\n## Reading map\n")[0]
    sections = re.split(r"^### PDF page (\d+)\n", paper, flags=re.M)
    require(len(sections) == 2 * len(pages) + 1, "Missing or duplicate transcript page")
    for n, (blocks, _, _) in enumerate(pages, 1):
        label, section = sections[2*n-1:2*n+1]
        require(label == str(n), f"Wrong transcript order at page {n}")
        require(f"(duodiscover-original.pdf#page={n})" in section, f"Wrong PDF link on {n}")
        passages = re.findall(r"^```text\n(.*?)^```$", section, re.M | re.S)
        require(len(passages) == 1, f"Expected one source passage on page {n}")
        actual = passages[0]
        expected = reader_display("".join(blocks), n)
        if actual != expected:
            at = next((i for i, (a, b) in enumerate(zip(actual, expected)) if a != b),
                      min(len(actual), len(expected)))
            line = expected[:at].count("\n") + 1
            raise SystemExit(f"Transcript mismatch on page {n}, line {line}, character {at+1}")
        captions = re.findall(r"^(Figure|Table) (\d+) \|", expected, re.M)
        links = re.findall(r"\(#(figure|table)-(\d+)-notes\)", section)
        require(links == [(kind.lower(), num) for kind, num in captions],
                f"Misplaced notes on page {n}")
        for kind, num in captions:
            anchor = f'<a id="{kind.lower()}-{num}-notes"></a>'
            require(guide.count(anchor) == 1, f"Missing or duplicate notes for {kind} {num}")
            if kind == "Figure":
                marker = f"**Image description · Figure {num} · PDF p. {n}**\n\n"
                text = section.partition(marker)[2].partition("[Detailed reading")[0]
                require(bool(text.strip()), f"Missing image description on page {n}")


def check_reading_view(guide, captions):
    front = guide.partition("\n## Paper text\n")[0]
    seen = []
    for part in re.split(r"(?=^#### (?:Figure|Table) [0-9]+ · )", front, flags=re.M):
        title = re.match(r"#### (Figure|Table) (\d+) · ", part)
        if not title:
            continue
        kind, num = title.groups()
        label = f"{kind} {num}"
        body, end, _ = part.partition(f"<summary>Original {kind.lower()} {num} caption</summary>")
        require(end, f"Missing original caption for {label}")
        link = re.search(r"\[PDF p\. (\d+)\]\(duodiscover-original.pdf#page=(\d+)\)", body)
        require(link and link[1] == link[2], f"Wrong reading-view page for {label}")
        require(f"(#{kind.lower()}-{num}-notes)" in body, f"Wrong notes for {label}")
        if kind == "Figure":
            require("**Image description**" in body, f"Missing description for {label}")
        else:
            rows = [line for line in body.splitlines() if line.startswith("| ")]
            require(len(rows) >= 3, f"Missing data for {label}")
            require(len({row.count("|") for row in rows}) == 1, f"Uneven columns in {label}")
        seen.append((kind, int(num), int(link[1])))
    require(seen == [c[:3] for c in captions], "Wrong reading-view figure or table order")
    require(front.count("<details>") == front.count("</details>"), "Unclosed reading panel")


def verify(pages, guide):
    check_transcript(pages, guide)
    locations = {}
    for m in LOC.finditer(guide):
        p, a, b, i, j = map(int, m.groups())
        require(1 <= p <= len(pages), m[0])
        ranges = pages[p-1][2]
        require(1 <= a <= b <= len(ranges), m[0])
        require((i, j) == (ranges[a-1][0], ranges[b-1][1]), m[0])
        locations[m[0]] = (p, a, b, i, j)
    rows = re.findall(r"^\| \[(\d+)\]\(duodiscover-original.pdf#page=(\d+)\) \| `(P[^`]+)` \|", guide, re.M)
    require(len(rows) == len(pages), "Missing page row")
    captions = []
    for p, (blocks, words, _) in enumerate(pages, 1):
        key = f"P{p:02}.B01-{len(blocks):02}.W001-{len(words):03}"
        require(rows[p-1] == (str(p), str(p), key) and key in locations, f"Missing page map {key}")
        for n, block in enumerate(blocks, 1):
            m = re.match(r"(Figure|Table) (\d+) \|", block)
            if m:
                captions.append((m[1], int(m[2]), p, n))
    entries = re.findall(r"^\*\*(Figure|Table) (\d+) \(p\. (\d+)\)\*\*.*?Caption B(\d+).*?(\bP\d+\.B\d+-\d+\.W\d+-\d+)", guide, re.M)
    seen = []
    for kind, num, page, block, ref in entries:
        p, a, b, _, _ = locations[ref]
        require(p == int(page) and a <= int(block) <= b, ref)
        label = "image" if kind == "Figure" else "table"
        expected = (f"**{kind} {num} (p. {page})** — **Original {label}** · Caption B{block} · "
                    f"[PDF p. {page}](duodiscover-original.pdf#page={page}) · `{ref}`")
        require(expected in guide, f"Wrong marker or PDF link for {kind} {num}")
        if kind == "Figure":
            require(b == int(block), f"Wrong image caption span {ref}")
        seen.append((kind, int(num), int(page), int(block)))
    require(guide.count("**Original image**") == 12, "Missing image marker")
    require(seen == captions and len(seen) == 30, "Caption order or location mismatch")
    require(sum(len(x[1]) for x in pages) == 18853 and len(pages) == 35, "Unexpected edition")
    check_reading_view(guide, captions)
    return locations


def paired_pages(pages, guide):
    """Print a personal offline reading view, keeping PDF and commentary distinct."""
    notes = {}
    index = guide.split("## Search design\n", 1)[1].split("## BoxWeave practice\n", 1)[0]
    for part in re.split(r"(?=^\*\*(?:Figure|Table) \d+ \(p\. )", index, flags=re.M):
        match = re.match(r"\*\*(Figure|Table) (\d+) ", part)
        if not match:
            continue
        body = re.split(r"\n(?:<a id=|#{2,3} |Use the five case|F\.4 on pp|The related-work)", part)[0]
        notes[match.groups()] = re.sub(r"\[Back to page \d+\]\(#pdf-page-\d+\)", "", body).strip()
    require(len(notes) == 30, "Missing figure or table note")
    print("# Offline reading view\n")
    print("Source record" + guide.split("Source record", 1)[1].split("Exact PDF text is below", 1)[0])
    print("Source blocks retain PDF text order. See the guide for font exceptions. "
          "The notes after each page are editorial. Keep this view local.\n")
    for p, (blocks, _, ranges) in enumerate(pages, 1):
        print(f"## PDF page {p}\n")
        pending = []
        for n, (raw, (lo, hi)) in enumerate(zip(blocks, ranges), 1):
            caption = re.match(r"(Figure|Table) (\d+) \|", raw)
            if caption:
                pending.append(notes[caption.groups()])
            print(f"**Source P{p:02} B{n:02} W{lo:03}-{hi:03}**\n")
            print("```text")
            print(visible(raw), end="" if raw.endswith("\n") else "\n")
            print("```\n")
        if pending:
            print("### Editorial notes for this page\n")
            print("\n\n".join(pending), end="\n\n")


def visible(raw):
    return raw.replace("\\x08", r"\x08").replace("\\t", r"\t")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("location", nargs="?", help="A Pxx.Bxx-xx.Wxxx-xxx reference from the guide")
    parser.add_argument("--word", type=int, help="One-based word on the selected page")
    parser.add_argument("--paired", action="store_true", help="Print the local page-by-page reading view")
    args = parser.parse_args()
    pages = read_pages()
    guide = GUIDE.read_text(encoding="utf-8")
    locations = verify(pages, guide)
    if args.paired:
        require(args.location is None and args.word is None, "Use --paired alone")
        paired_pages(pages, guide)
        return
    if not args.location:
        require(args.word is None, "Specify a location with --word")
        print(f"Verified {len(pages)} Markdown pages against the PDF, {sum(len(x[0]) for x in pages)} blocks, "
              f"{sum(len(x[1]) for x in pages)} words, {len(locations)} spans and 30 captions.")
        return
    require(args.location in locations, "Copy an exact location from the guide")
    p, a, b, i, j = locations[args.location]
    blocks, words, ranges = pages[p-1]
    if args.word is not None:
        require(i <= args.word <= j, "Word outside the selected span")
        w = words[args.word-1]
        print(f"P{p:02} B{w[5]+1:02} W{args.word:03} {w[4]!r} bbox={w[:4]}")
        return
    for n in range(a, b+1):
        lo, hi = ranges[n-1]
        print(f"--- P{p:02} B{n:02} W{lo:03}-{hi:03} ---")
        print(blocks[n-1].replace("\x08", r"\x08").replace("\t", r"\t"), end="")


if __name__ == "__main__":
    main()
