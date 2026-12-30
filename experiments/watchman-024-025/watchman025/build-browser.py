import relief as F,tempfile,pathlib
with tempfile.TemporaryDirectory() as d:
 p=pathlib.Path(d);src=p/'source';src.mkdir();F.recover(src,p)
 lex=(src/'living-lexicon.js').read_text()
 h=(F.R/'shell.html').read_text().replace('/* LEXICON */',lex).replace('/* ADAPTER */',(F.R/'browser-core.cjs').read_text())
 (F.R/'Fileport-Relief-025.html').write_text(h)
