from pathlib import Path
r=Path(__file__).resolve().parent
(r/'WATCHMAN-024-The-Living-Witness.html').write_text((r/'report-shell.html').read_text().replace('/* CORE */',(r/'field-core.js').read_text()))
