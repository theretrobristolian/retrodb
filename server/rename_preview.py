"""Compact, interactive rename previews; never alter the rename plan."""
from collections import Counter
import sys
import shutil
import textwrap


def show(rows, action):
    counts = Counter(row["status"] for row in rows)
    print(f"[SUMMARY] {len(rows)} ROMs | {counts['VALID']} unchanged | {counts['RENAME']} proposed | {counts['REVIEW']} review")
    reviews = [r for r in rows if r["status"] == "REVIEW"]
    for reason, count in Counter(r["reason"] for r in reviews).most_common():
        print(f"  Review: {count} - {reason}")
    if action != "preview":
        return
    changes = [r for r in rows if r["status"] == "RENAME"]
    if not changes and not reviews:
        return
    def lines(items):
        for row in items:
            if row["status"] == "RENAME":
                yield "[PROPOSED] " + row["source"] + " -> " + row["target"]
            else:
                yield "[REVIEW] " + row["source"] + " | " + row["reason"]
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        for line in lines(changes + reviews):
            print(line)
        return
    while True:
        try:
            choice = input("Details: [p] proposed changes, [r] reviews, [a] all, [Enter] continue: ").strip().lower()
        except EOFError:
            return
        if not choice:
            return
        if choice not in ("p", "r", "a"):
            continue
        items = changes if choice == "p" else reviews if choice == "r" else changes + reviews
        if not items:
            print("[INFO] No entries in this category.")
            continue
        width, height = shutil.get_terminal_size((100, 24))
        rendered = [part for line in lines(items) for part in textwrap.wrap(line, width=max(20, width-2), subsequent_indent="  ", break_long_words=True, break_on_hyphens=False)]
        page_size = max(4, height-6)
        pages = (len(rendered)+page_size-1)//page_size
        page = 0
        while True:
            print(f"\n--- Details {page+1}/{pages} ---")
            print("\n".join(rendered[page*page_size:(page+1)*page_size]))
            try:
                command = input("[Enter/n] next | [b] back | [q] summary: ").strip().lower()
            except EOFError:
                return
            if command == "q":
                break
            if command == "b":
                page = max(0, page-1)
            elif command in ("", "n"):
                if page+1 >= pages:
                    break
                page += 1
