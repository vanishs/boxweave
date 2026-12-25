"""Read the pinned local DuoDiscover PDF beside its guide. No network access."""
import argparse
import hashlib
import re
import unicodedata
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent
PDF = HERE / "duodiscover-original.pdf"
GUIDE = HERE / "duodiscover.md"
SHA256 = "7e2f3b23b12b5673ed51eebc105672b0e9ebc661e6c39293b764b0a55c6bc80b"

REQUIRED = (
    ["authors", "abstract", "references", "acknowledgments", "appendix", "eq-1", "verification-record"]
    + [f"sec-{n}" for n in range(1, 7)]
    + [f"sec-2-{n}" for n in range(1, 5)]
    + [f"sec-3-{n}" for n in range(1, 3)]
    + [f"sec-{letter}" for letter in "abcdef"]
    + [f"sec-a-{n}" for n in range(1, 2)]
    + [f"sec-b-{n}" for n in range(1, 3)]
    + [f"sec-c-{n}" for n in range(1, 7)]
    + [f"sec-d-{n}" for n in range(1, 6)]
    + [f"sec-e-{n}" for n in range(1, 4)]
    + [f"sec-f-{n}" for n in range(1, 6)]
    + [f"figure-{n}" for n in range(1, 13)]
    + [f"table-{n}" for n in range(1, 19)]
    + [f"fn-{n}" for n in range(1, 6)]
    + [f"ref-{n}" for n in range(1, 76)]
)


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def read_pages():
    data = PDF.read_bytes()
    require(hashlib.sha256(data).hexdigest() == SHA256, "PDF revision mismatch")
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        pages = []
        captions = []
        for p in pdf:
            blocks = [b[4] for b in p.get_text("blocks", sort=False)]
            words = p.get_text("words", sort=False)
            require("".join(blocks) == p.get_text(sort=False), f"Text mismatch on {p.number+1}")
            cursor = 0
            for index, raw in enumerate(blocks):
                start = cursor
                while cursor < len(words) and words[cursor][5] == index:
                    cursor += 1
                checked = "".join(ch for ch in raw if ch == "\n" or ord(ch) >= 32)
                if cursor == start:
                    require(not checked.strip(), f"Empty block on {p.number+1}")
                    continue
                joined = "".join(w[4] for w in words[start:cursor])
                require(joined == "".join(checked.split()), f"Word mismatch P{p.number+1} B{index+1}")
                caption = re.match(r"(Figure|Table) (\d+) \| (.*)", checked, re.S)
                if caption:
                    captions.append((caption.group(1), int(caption.group(2)), p.number + 1, caption.group(3)))
            require(cursor == len(words), "Unmapped words")
            pages.append((blocks, words))
    return pages, captions


def norm(text):
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("×", "x").replace("–", "-").replace("—", "-").replace("’", "'")
    text = text.replace("τ", "t").replace("𝜏", "t")
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"[^a-z0-9]+", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


def check_guide(guide, captions):
    require("## Paper text" not in guide, "Paper text dump is still in the guide")
    require("## BoxWeave practice" not in guide, "BoxWeave practice notes must stay out of the paper transcription")
    require('<a id="boxweave-practice"></a>' not in guide, "BoxWeave practice anchor must stay out of the paper transcription")
    require(guide.count("**Image description** · [PDF p.") == 12, "Expected 12 image descriptions")
    require(guide.count("**Caption.**") == 30, "Expected 30 captions")
    ids = re.findall(r'<a id="([^"]+)"></a>', guide)
    require(len(ids) == len(set(ids)), "Duplicate anchor")
    present = set(ids)
    for anchor in REQUIRED:
        require(anchor in present, f"Missing anchor {anchor}")
    for target in re.findall(r"\]\(#([^)]+)\)", guide):
        require(target in present, f"Broken jump #{target}")
    for n in range(1, 36):
        require(f"(duodiscover-original.pdf#page={n})" in guide, f"Missing PDF page link {n}")

    body = guide.split('<a id="references"></a>', 1)[0] + guide.split('<a id="sec-a"></a>', 1)[1]
    body = body.split('<a id="verification-record"></a>', 1)[0]
    plain = re.sub(r"\[[^\]]*\]\([^)]+\)", "", body)
    plain = re.sub(r"^#+ .+$", "", plain, flags=re.M)
    for pattern, label in (
        (r"§[0-9A-F](?:\.[0-9])?", "section"),
        (r"Appendix [A-F](?:\.[0-9])?", "appendix"),
        (r"Figure [0-9]+", "figure"),
        (r"Table [0-9]+", "table"),
        (r"Section [1-6]", "section name"),
        (r"Eq\. [0-9]", "equation"),
    ):
        leftover = re.findall(pattern, plain)
        if leftover:
            raise SystemExit(f"Unlinked {label} reference: {leftover[0]}")

    folded = norm(guide)
    seen = []
    for kind, num, page, caption in captions:
        key = " ".join(norm(caption).split()[:12])
        require(key in folded, f"Missing caption text for {kind} {num}")
        marker = f'<a id="{kind.lower()}-{num}"></a>'
        require(guide.count(marker) == 1, f"Missing jump target for {kind} {num}")
        seen.append((kind, num, page))
    require(len(seen) == 30, "Expected 12 figures and 18 tables")
    require([item[1] for item in seen if item[0] == "Figure"] == list(range(1, 13)), "Figure order")
    require([item[1] for item in seen if item[0] == "Table"] == list(range(1, 19)), "Table order")

    for n in range(1, 13):
        part = guide.split(f'<a id="figure-{n}"></a>', 1)[1].split("<a id=", 1)[0]
        require("**Image description**" in part, f"Figure {n} has no image description")
        require(f"(duodiscover-original.pdf#page=" in part, f"Figure {n} has no PDF page link")
    for n in range(1, 19):
        part = guide.split(f'<a id="table-{n}"></a>', 1)[1].split("<a id=", 1)[0]
        rows = [line for line in part.splitlines() if line.startswith("| ")]
        require(len(rows) >= 3, f"Table {n} has no data")
        require(len({row.count("|") for row in rows}) == 1, f"Uneven columns in table {n}")
        require(part.index("**Caption.**") < part.index("| "), f"Table {n} caption is not above the table")
    require("| MLA | P | P/C | P | C† | C | P† |" in guide, "Figure 7 MLA winners drifted")
    require("| Sparse MLA | D | D | D | D | C/D | C |" in guide, "Figure 7 Sparse MLA winners drifted")
    require("| Kimi Delta Attention | D | P/D | D | D |" in guide, "Figure 7 KDA winners drifted")
    require("| Workload | True evaluation | Yardstick |" in guide, "Table 3 headers drifted")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--page", type=int, help="Print one PDF page after the checks pass")
    args = parser.parse_args()
    pages, captions = read_pages()
    guide = GUIDE.read_text(encoding="utf-8")
    check_guide(guide, captions)
    require(len(pages) == 35 and sum(len(words) for _, words in pages) == 18853, "Unexpected edition")
    if args.page is not None:
        require(1 <= args.page <= 35, "Page out of range")
        print(pages[args.page - 1][0] and "".join(pages[args.page - 1][0]), end="")
        return
    print(
        f"Verified the pinned PDF and the guide: {len(pages)} pages, "
        f"{sum(len(blocks) for blocks, _ in pages)} blocks, "
        f"{sum(len(words) for _, words in pages)} words, 30 captions, and the in-document jumps."
    )


if __name__ == "__main__":
    main()
