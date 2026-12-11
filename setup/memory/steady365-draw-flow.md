---
name: steady365-draw-flow
description: How steady365 images get made (as of 2026-12-11): text-free Higgsfield scenes + HTML text overlay; auto-draw weekdays 9–19 every 10 min, ≤5 credits; per-slide edits
metadata:
  type: feedback
---

The user wants a convenient loop: see the image, say what to fix (per slide), and have the changed slides redrawn via Higgsfield without extra steps. They hated Claude-made HTML art and images where the AI renders lots of text.

**Why:** the 12/9 drafts (rich text-free scene art + text overlaid in HTML) looked best; all-text-in-image prompts looked flat and risked garbled Japanese. An edit once dropped the liked cover art (art list rewritten), which upset them.

**How to apply:**
- Higgsfield draws **text-free scene art only** (draw.HF_RULES); titles/cards are overlaid by the draft HTML (finish-drafts.yml renders art+text).
- Keep already-drawn art unless the user asks to change that image (ref_flow.keep_art, hf_guide `redraw`).
- Dashboard "고칠 점 보내기" goes to Claude directly (inbox.py + claude-ask.yml), not the GitHub API edit pipeline; local Claude edits only the asked slides, draws changed art via Higgsfield (≤5 credits), renders, replies (user decided 2026-12-11 after the API edit rewrote everything).
- Drafts still drawing/editing must not be publishable (a half-done draft got posted 2026-12-11; IG/Threads API delete failed, user deletes in-app).
- Edits can target specific slides (`[2,3장만]` prefix); other slides stay byte-identical.
- Auto-draw: scheduled task steady365-make-art runs **weekdays 9–19, every 10 min** (user chose 2026-12-11). It draws only queued items ≤5 credits; over 5 needs "진행". Outside those hours, draw when the user says "그림 그려줘".
- Price: image 1.25 credits, background removal +1 (2026-12-11). Show the real estimate before spending more than expected.
- Trend/meme plans draw only after the user presses "이대로 그리기".
- Related: [[steady365-ref-rule]].
