# Pull Request

## 📝 Summary

<!--
Provide a clear and concise summary of your changes.
Reference related issues using: "Fixes #123", "Closes #456", "Relates to #789".
-->

Brief description of the changes.

**Related Issues:**
- Fixes #<!-- issue number -->

## 🔧 Type of Change

- [ ] 🐛 **Bug fix** - non-breaking change that fixes an issue
- [ ] ✨ **New feature** - non-breaking change that adds functionality
- [ ] 💥 **Breaking change** - causes existing functionality to not work as expected
- [ ] 📚 **Documentation** - changes to documentation only
- [ ] 🔄 **Refactoring** - neither fixes a bug nor adds a feature
- [ ] ⚡ **Performance** - changes that improve performance
- [ ] 🧪 **Tests** - adding or correcting tests
- [ ] 🔧 **Build/CI** - changes to build or CI configuration

## 🚀 Changes Made

### Components Modified
- [ ] `press/` - Core package
- [ ] `press/commands.py` - Command registry (simple, parametric and special commands)
- [ ] `press/transforms/` - Text transformation modules
- [ ] `press/clipboard.py` - Clipboard integration
- [ ] `press/__main__.py` - CLI parser + entry point
- [ ] `press/_cli_helpers.py` - Shared I/O helpers
- [ ] `press/_cli_dict.py` - dict command group
- [ ] `press/_cli_config.py` - config command group
- [ ] `press/_cli_daemon.py` - daemon command group
- [ ] `press/_cli_*.py` (other) - stash / chain / trace / notify / catalog
- [ ] `press/keystrokes.py` - Input synthesis (`type`)
- [ ] `press/_pipe.py` - Named-pipe client (CLI → daemon delegation)
- [ ] `press/config.py` - Configuration loader and management
- [ ] `press/daemon/` - Daemon package (tray, hotkeys, dispatch, pipe server)
- [ ] `test/` - Tests
- [ ] `docs/` - Documentation
- [ ] `CHANGELOG.md` - Changelog entry added
- [ ] `ROADMAP.md` - Roadmap updated
- [ ] CI/GitHub workflows
- [ ] Other: _______________

### Specific Changes
- <!-- List your changes here -->

## 🧪 Testing

### Test Coverage
- [ ] Unit tests added/updated
- [ ] Manual testing verified
- [ ] Edge cases covered

### Test Scenarios
1.
2.
3.

### Test Environment
- **Python version(s):**
- **OS:**
- **uv version:** (`uv --version`)

## ✅ Pre-Review Checklist

### Code Quality
- [ ] Self-review completed
- [ ] Follows project style (Ruff, MyPy pass)
- [ ] Comments in English
- [ ] Debug code removed
- [ ] EAFP style applied where appropriate

### Testing
- [ ] `uv run pytest` passes
- [ ] `uv run ruff check .` passes
- [ ] `uv run mypy press/` passes
- [ ] `uv run ruff format --check .` passes

### Documentation
- [ ] Docstrings updated
- [ ] User-facing docs updated if needed

## 📚 Additional Context

<!-- Any other relevant context, links, or notes. -->
