"""Sonitura memory (preview) — local archive + distillation of your AI conversation history.

Stage M0/M1 of the burnban.dev blueprint (see BLUEPRINT.md):
  archiver  — rescues ~/.claude/projects and ~/.codex/sessions transcripts into
              ~/.glance/archive/ before the CLIs prune them (Claude Code: 30 days)
  ingestion — parses each archived session once, filters to human text, redacts
              secrets, and LLM-distills it into a structured record in
              ~/.glance/memory.sqlite (with full-text search)

Run from the repo root:  python -m memory {archive|ingest|status|search|show}
"""
