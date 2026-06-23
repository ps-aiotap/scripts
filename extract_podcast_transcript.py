#!/usr/bin/env python3
"""Extract a full transcript from Apple Podcasts on macOS.

Looks up the episode in the local Podcasts library database, finds the cached
TTML transcript file, and writes plain text to stdout or a file.

Usage:
  python3 scripts/extract_podcast_transcript.py "Why Local AI Matters"
  python3 scripts/extract_podcast_transcript.py "Why Local AI Matters" --podcast "AI Daily Brief"
  python3 scripts/extract_podcast_transcript.py --list "local AI"
  python3 scripts/extract_podcast_transcript.py "Why Local AI Matters" -o transcript.txt
  python3 scripts/extract_podcast_transcript.py "Why Local AI Matters" --show-path
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

PODCASTS_GROUP = Path.home() / "Library/Group Containers/243LU875E5.groups.com.apple.podcasts"
LIBRARY_DB = PODCASTS_GROUP / "Documents/MTLibrary.sqlite"
TTML_BASE = PODCASTS_GROUP / "Library/Cache/Assets/TTML"

TT_NS = "http://www.w3.org/ns/ttml"
PODCASTS_NS = "http://podcasts.apple.com/transcript-ttml-internal"
UNIT_ATTR = f"{{{PODCASTS_NS}}}unit"
SPAN_TAG = f"{{{TT_NS}}}span"
P_TAG = f"{{{TT_NS}}}p"


@dataclass(frozen=True)
class Episode:
    title: str
    podcast: str
    store_track_id: int
    transcript_identifier: str

    @property
    def ttml_path(self) -> Path:
        return TTML_BASE / f"{self.transcript_identifier}-{self.store_track_id}.ttml"


def connect_db() -> sqlite3.Connection:
    if not LIBRARY_DB.exists():
        raise SystemExit(f"Podcasts library not found: {LIBRARY_DB}")
    return sqlite3.connect(f"file:{LIBRARY_DB}?mode=ro", uri=True)


def search_episodes(title_query: str, podcast_query: str | None = None) -> list[Episode]:
    sql = """
        SELECT
            e.ZTITLE,
            p.ZTITLE,
            e.ZSTORETRACKID,
            COALESCE(
                NULLIF(e.ZTRANSCRIPTIDENTIFIER, ''),
                NULLIF(e.ZENTITLEDTRANSCRIPTIDENTIFIER, ''),
                NULLIF(e.ZFREETRANSCRIPTIDENTIFIER, '')
            )
        FROM ZMTEPISODE e
        JOIN ZMTPODCAST p ON e.ZPODCAST = p.Z_PK
        WHERE e.ZTITLE LIKE ?
    """
    params: list[str] = [f"%{title_query}%"]
    if podcast_query:
        sql += " AND p.ZTITLE LIKE ?"
        params.append(f"%{podcast_query}%")
    sql += " ORDER BY e.ZDOWNLOADDATE DESC, e.ZTITLE"

    with connect_db() as conn:
        rows = conn.execute(sql, params).fetchall()

    episodes: list[Episode] = []
    for title, podcast, track_id, ident in rows:
        if not ident or track_id is None:
            continue
        episodes.append(
            Episode(
                title=title or "",
                podcast=podcast or "",
                store_track_id=int(track_id),
                transcript_identifier=ident,
            )
        )
    return episodes


def extract_sentences(root: ET.Element) -> list[str]:
    sentences: list[str] = []
    for span in root.iter(SPAN_TAG):
        if span.attrib.get(UNIT_ATTR) != "sentence":
            continue
        words = [
            w.text
            for w in span
            if w.tag == SPAN_TAG
            and w.attrib.get(UNIT_ATTR) == "word"
            and w.text
        ]
        if words:
            sentences.append(" ".join(words))
    return sentences


def extract_paragraphs(root: ET.Element) -> list[str]:
    paragraphs: list[str] = []
    for p in root.iter(P_TAG):
        sentences = []
        for span in p:
            if span.tag != SPAN_TAG or span.attrib.get(UNIT_ATTR) != "sentence":
                continue
            words = [
                w.text
                for w in span
                if w.tag == SPAN_TAG
                and w.attrib.get(UNIT_ATTR) == "word"
                and w.text
            ]
            if words:
                sentences.append(" ".join(words))
        if sentences:
            paragraphs.append(" ".join(sentences))
    return paragraphs


def parse_ttml(path: Path, fmt: str) -> str:
    root = ET.parse(path).getroot()
    if fmt == "paragraphs":
        blocks = extract_paragraphs(root)
        return "\n\n".join(blocks)
    sentences = extract_sentences(root)
    if fmt == "sentences":
        return "\n".join(sentences)
    return " ".join(sentences)


def pick_episode(episodes: list[Episode], title_query: str) -> Episode:
    if not episodes:
        raise SystemExit(
            f"No episodes matching {title_query!r} with transcript metadata in Podcasts."
        )
    if len(episodes) == 1:
        return episodes[0]

    print("Multiple matches — pick one with --podcast or a more specific title:\n", file=sys.stderr)
    for i, ep in enumerate(episodes, 1):
        cached = "cached" if ep.ttml_path.exists() else "not cached"
        print(f"  {i}. [{cached}] {ep.title}", file=sys.stderr)
        print(f"     Podcast: {ep.podcast}", file=sys.stderr)
    raise SystemExit(f"\n{len(episodes)} matches found.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract a transcript from Apple Podcasts (macOS)."
    )
    parser.add_argument(
        "title",
        nargs="?",
        help="Episode title search string (substring match).",
    )
    parser.add_argument(
        "--podcast",
        "-p",
        help="Optional podcast name search string.",
    )
    parser.add_argument(
        "--list",
        "-l",
        action="store_true",
        help="List matching episodes and exit.",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        help="Write transcript to this file (default: stdout).",
    )
    parser.add_argument(
        "--format",
        "-f",
        choices=("plain", "paragraphs", "sentences"),
        default="paragraphs",
        help="Output format (default: paragraphs).",
    )
    parser.add_argument(
        "--show-path",
        action="store_true",
        help="Print the TTML file path only.",
    )
    args = parser.parse_args()

    if not args.title:
        parser.error("title is required unless using --help")

    episodes = search_episodes(args.title, args.podcast)

    if args.list:
        if not episodes:
            raise SystemExit(f"No episodes matching {args.title!r}.")
        for ep in episodes:
            status = "cached" if ep.ttml_path.exists() else "not cached"
            print(f"[{status}] {ep.title}")
            print(f"  Podcast: {ep.podcast}")
            print(f"  Track ID: {ep.store_track_id}")
            print(f"  TTML: {ep.ttml_path}")
            print()
        return

    episode = pick_episode(episodes, args.title)
    ttml_path = episode.ttml_path

    if not ttml_path.exists():
        raise SystemExit(
            "Transcript metadata found, but TTML file is not cached locally.\n"
            f"Episode: {episode.title}\n"
            f"Expected: {ttml_path}\n\n"
            "Open the episode in Podcasts, view the transcript once, or download "
            "the episode, then run this script again."
        )

    if args.show_path:
        print(ttml_path)
        return

    header = (
        f"{episode.podcast} — {episode.title}\n"
        f"Track ID: {episode.store_track_id}\n"
        f"Source: {ttml_path}\n\n"
    )
    body = parse_ttml(ttml_path, args.format)
    text = header + body

    if args.output:
        args.output.write_text(text, encoding="utf-8")
        print(f"Wrote {len(text):,} characters to {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
