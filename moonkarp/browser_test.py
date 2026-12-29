from pathlib import Path
import tempfile,threading,json,os
from playwright.sync_api import sync_playwright
from archive import Archive
from server import serve
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp);a=Archive(p/'catalog.sqlite',p/'side.sqlite');folder=p/'drive';folder.mkdir();(folder/'sample.txt').write_text('unchanged')
 srv,url=serve(a);threading.Thread(target=srv.serve_forever,daemon=True).start()
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_BIN'),args=['--no-sandbox']);ctx=b.new_context(viewport={'width':390,'height':844});page=ctx.new_page();errors=[];foreign=[]
  page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda r:foreign.append(r.url) if not r.url.startswith(url.split('/?')[0]) else None)
  page.goto(url);page.locator('#path').fill(str(folder));page.locator('#alias').fill('Fixture drive');page.click('#inspect');page.locator('#scan').wait_for();page.click('#scan');page.locator("#scanstatus").get_by_text("complete",exact=False).wait_for()
  page.locator('#q').fill('sample');page.click('#find');page.get_by_text('sample.txt',exact=True).wait_for()
  assert 'Fixture drive' in page.locator('#results').inner_text()
  folder.rename(p/'offline');page.click('#find');page.get_by_text('Reconnect Fixture drive',exact=True).wait_for()
  file=p/'fileport.json';file.write_text(json.dumps({'schema':'fileport.archive-catalog/v1','workspace':'demo','files':[{'id':'12345678-1234-1234-1234-123456789abc','display_name':'Cloud song.wav','state':'staged','storage_provider':'neon','bytes':10}]}))
  page.locator('#import').set_input_files(str(file));page.get_by_text('Remembered 1 fileport records').wait_for();page.locator('#q').fill('Cloud song');page.click('#find');page.get_by_text('Cloud song.wav',exact=True).wait_for()
  page.reload();page.locator('#q').fill('Cloud song');page.click('#find');page.get_by_text('Cloud song.wav',exact=True).wait_for()
  fresh=b.new_context();r=fresh.request.get(url.split('/?')[0]+'/api/search');assert r.status==403
  assert not errors and not foreign,(errors,foreign);print('6 browser controls: scan, reconnect, import, search, restart, owner isolation; no external requests')
  b.close()
 srv.shutdown();srv.server_close()
