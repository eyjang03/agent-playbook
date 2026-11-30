---
name: playbook-tools
description: Install or check Agent Playbook tools in Claude Code and Codex, including humanizer, humanize-korean, ponytail-pass, HyperFrames, frontend-design, web-design-guidelines, NVIDIA SkillSpector and SkillEvaluator, Docling and Xcode skills. Use for "install the playbook tools", first-time setup or a tools status check.
---

# Playbook tools

## 1. Is the playbook running?

Run `python3 scripts/playbook.py status` from this plugin's folder. Each app the user has should show a recent `rules` and `context` run. If an app shows "never ran": in Codex, the plugin's hooks probably still need approving; in Claude Code, check that the plugin is installed and enabled (`claude plugin list`).

## 2. Tools

1. Read `tools/tools.md` in this plugin's folder.
2. During a general tools setup or a Ponytail migration, follow the Ponytail section in `tools/tools.md`. Keep the upstream plugin disabled and use the bundled `ponytail-pass`. A request for a single tool covers that tool.
3. Use the person's work to narrow the list. Offer SkillSpector to people who install outside skills, SkillEvaluator to skill authors, Docling for difficult documents and Apple’s skills for Xcode projects. If they named a tool, go straight to it.
4. Check each relevant app for the skill and its shell for the CLI. A bundled skill can be available while its command is missing. Report what works and which choices still need a dependency.
5. Install the tools and app scopes the person chose. Reuse a working CLI across apps that can reach it. For a missing prerequisite such as Node.js, uv, a Python runtime or Xcode, describe the download and get their choice. A plugin update alone requests no tool installs.
6. Repeat each selected tool's check from the app where it will run. For newly imported Apple skills, also check the skill picker in a fresh session. Report any remaining app approval or setup step.

Skip tools the user already gets another way, such as a synced or customized copy; installing a second copy makes it appear twice.
