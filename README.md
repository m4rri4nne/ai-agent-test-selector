# 🧪 AI Agent Test Selector

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/) [![Powered by Claude](https://img.shields.io/badge/powered%20by-Claude-D97757?logo=anthropic&logoColor=white)](https://www.anthropic.com/) [![License: MIT](https://img.shields.io/badge/license-MIT-a1c181)](#-license) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-ff69b4)](#-development) [![Made with ✨ vibes](https://img.shields.io/badge/made%20with-%E2%9C%A8%20vibes-blueviolet)](#)

Stop running your entire test suite for a one-line fix. This CLI looks at a GitHub pull request, figures out exactly which functions/classes changed, and asks **Claude** to pick the tests that actually matter — so you get a fast, targeted test command instead of a coffee-break-length CI run.

Supports **Python** (pytest) and **PHP** (PHPUnit) repositories out of the box, including PRs that touch both.

## ✨ How it works

```
   GitHub PR                 Your repo
      │                          │
      ▼                          ▼
 ┌─────────┐              ┌──────────────┐
 │  Diff   │              │     Test     │
 │ Parser  │              │  Discovery   │
 └────┬────┘              └──────┬───────┘
      │  changed symbols         │  available tests
      └───────────┬──────────────┘
                   ▼
             ┌───────────┐
             │  Claude   │   "which tests are relevant?"
             │ (AI Agent)│
             └─────┬─────┘
                   ▼
        ✅ ranked test selection
           + ready-to-run test command(s)
```

1. **Fetch** — pulls the changed files and metadata for a PR via the GitHub REST API.
2. **Parse** — walks the unified diff and identifies exactly which functions, classes, and methods were touched (not just which lines), using Python's `ast` module for `.py` files and a `tree-sitter` PHP grammar for `.php` files.
3. **Discover** — scans your repo for tests recognized by each language's adapter (`test_*.py` / `*_test.py` for pytest, `*Test.php` for PHPUnit) and indexes every test, along with its imports and the symbols it references.
4. **Select** — sends the changed symbols and available tests to Claude, which reasons about direct references, import relationships, and one hop of transitivity to decide what's relevant.
5. **Report** — prints a color-coded table (or JSON) with relevance, confidence score, and reasoning for each selected test, plus a copy-pasteable run command (`pytest ...` and/or `vendor/bin/phpunit ...`, depending on which languages the selected tests belong to).

## 🚀 Getting started

### Prerequisites

- Python 3.10+
- An [Anthropic API key](https://console.anthropic.com/)
- A [GitHub personal access token](https://github.com/settings/tokens) with read access to the target repo

### Setting up a new local environment

1. **Clone the repo**

   ```bash
   git clone <your-repo-url>
   cd ai-agent-test-selector
   ```

2. **Create a virtual environment**

   ```bash
   python3 -m venv venv
   ```

3. **Activate it**

   ```bash
   source venv/bin/activate      # macOS/Linux
   venv\Scripts\activate         # Windows
   ```

4. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

5. **Configure your credentials**

   Copy the example env file:

   ```bash
   cp .env.example .env
   ```

   Then fill in `.env` with your keys:

   ```dotenv
   ANTHROPIC_API_KEY=sk-ant-...
   GITHUB_TOKEN=ghp_...
   # Optional — defaults to claude-sonnet-4-6
   # ANTHROPIC_MODEL=claude-sonnet-4-6
   ```

6. **Verify the setup**

   ```bash
   pytest
   ```

   If the test suite runs, your environment is ready. When you're done working, deactivate the virtual environment with `deactivate`.

## 🎯 Usage

Run it from the root of the repository you want to test, pointing at any PR:

```bash
python main.py --repo owner/repo --pr 123
```

### Options

| Flag | Description | Default |
|---|---|---|
| `--pr` | Pull request number (required) | — |
| `--repo` | Repository in `owner/repo` format (required) | — |
| `--min-relevance` | Minimum relevance to include: `low`, `medium`, `high` | `medium` |
| `--output-format` | Output as `table` or `json` | `table` |
| `--verbose` | Enable debug logging | `false` |

### Example

```bash
python main.py --repo octocat/hello-world --pr 42 --min-relevance high --output-format json
```

This prints the selected tests with their relevance and confidence, plus a ready-to-go command like:

```bash
pytest tests/test_auth.py tests/test_session.py -v
```

For a PHP repository, or a PR that touches both languages, you'd instead see (or in addition):

```bash
vendor/bin/phpunit tests/AuthTest.php tests/SessionTest.php
```

## 📁 Project layout

```
main.py                  CLI entrypoint — wires everything together
config.py                Loads & validates ANTHROPIC_API_KEY / GITHUB_TOKEN
src/
  github_client.py       Fetches PR files & metadata from the GitHub API (with retries)
  diff_parser.py         Dispatches diff hunks to the owning language adapter
  test_discovery.py      Dispatches repo scanning to every registered language adapter
  language_adapters.py   Per-language plugins: Python (ast) and PHP (tree-sitter) symbol
                          extraction, test discovery, and run-command formatting
  diff_utils.py          Language-agnostic unified-diff hunk parsing, shared by every adapter
  models.py              Shared result types (ChangedSymbol, TestItem)
  ai_agent.py            Calls Claude to select relevant tests
  reporter.py            Renders results as a table or JSON
tests/                   Unit tests for the adapters, parser & discovery modules
```

### 🌐 Adding another language

Language support is pluggable — see `src/language_adapters.py`. To add one:

1. Write a class implementing `LanguageAdapter` (`owns_file`, `extract_symbols`, `discover_tests`, `format_run_command`).
2. Register an instance of it in `ADAPTERS`.

Nothing in `main.py`, `diff_parser.py`, `test_discovery.py`, or `ai_agent.py` needs to change.

## 🧑‍💻 Development

Run the test suite with:

```bash
pytest
```

## 📄 License

MIT — feel free to use, modify, and share.
