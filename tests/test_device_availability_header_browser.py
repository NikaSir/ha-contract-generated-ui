"""Real-browser checks for the registered production entrypoint.

Run with: NIKAS_CHROMIUM=/usr/bin/chromium python -m pytest -q
  tests/test_device_availability_header_browser.py
Playwright and a Chromium binary are optional browser-test dependencies. This
stand mocks only the HA host, icon component and API; it executes the real panel.
"""
from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import shutil

import pytest

playwright_api = pytest.importorskip("playwright.sync_api")
ROOT = Path(__file__).parents[1]
FRONTEND = ROOT / "custom_components" / "contract_generated_ui" / "frontend"
HTML = """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<style>
:root{--primary-color:#03a9d9;--primary-background-color:#f8f8f8;--card-background-color:#fff;--divider-color:#dfe3e8;--primary-text-color:#17191c;--secondary-text-color:#68737d}
body{margin:0}#host{position:absolute;inset:0;overflow:hidden}
ha-icon{display:inline-block}
</style><div id="host"></div><script type="module">
import {NikasDeviceAvailabilityPanel} from '/device-availability-panel.js?build=b011';
// Test-only icon host: production uses Home Assistant's registered ha-icon.
customElements.define('ha-icon', class extends HTMLElement {
  static get observedAttributes(){return ['icon'];}
  constructor(){super();this.attachShadow({mode:'open'});}
  connectedCallback(){this.render();} attributeChangedCallback(){this.render();}
  render(){const paths={
    'mdi:menu':'M3 6h18v2H3V6m0 5h18v2H3v-2m0 5h18v2H3v-2',
    'mdi:refresh':'M17.65 6.35A7.95 7.95 0 0 0 12 4a8 8 0 1 0 7.75 10h-2.08A6 6 0 1 1 12 6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35Z',
    'mdi:check':'m9 16.17-4.17-4.17-1.42 1.41L9 19 21 7l-1.41-1.41L9 16.17Z',
    'mdi:alert-circle-outline':'M11 7h2v6h-2V7m0 8h2v2h-2v-2m1-13a10 10 0 1 0 0 20 10 10 0 0 0 0-20m0 2a8 8 0 1 1 0 16 8 8 0 0 1 0-16',
    'mdi:wifi':'M12 18.5 8.5 15a5 5 0 0 1 7 0L12 18.5M5.7 12.2l-2-2a12 12 0 0 1 16.6 0l-2 2a9 9 0 0 0-12.6 0M.9 7.4l2 2a13 13 0 0 1 18.2 0l2-2a16 16 0 0 0-22.2 0'};
    this.shadowRoot.innerHTML=`<style>:host{display:inline-flex;width:var(--mdc-icon-size,24px);height:var(--mdc-icon-size,24px)}svg{width:100%;height:100%;fill:currentColor}</style><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[this.getAttribute('icon')] || 'M4 4h16v16H4V4m2 2v12h12V6H6'}"/></svg>`;
  }
});
window.calls=[];window.menuEvents=[];window.locationEvents=[];window.mode='success';
window.addEventListener('hass-toggle-menu',e=>menuEvents.push({bubbles:e.bubbles,composed:e.composed}));
window.addEventListener('location-changed',()=>locationEvents.push(location.pathname));
window.states={};
for (const [slug,name,total,online,offline,extra] of [
 ['okna','Окна',12,11,1,0], ['svet','Свет',12,9,0,3], ['other','Другое',12,10,0,2]
]) {
 states[`sensor.entity_availability_${slug}_group_summary`]={state:String(total),attributes:{
  group_name:name,total_entities:total,essential:total-extra,online,offline,
  non_essential:extra,non_essential_online:extra,non_essential_offline:0,
  stale:0,low_battery:0,poor_signal:0,
  entities:['sensor.'+slug],display_names:{['sensor.'+slug]:name}
 }};
}
window.registryCalls=[];
window.hass={states,callWS:async({type})=>{
 registryCalls.push(type);
 if(type==='config/label_registry/list') return [{label_id:'important',name:'Важное'},{label_id:'windows',name:'Окна'}];
 if(type==='config/entity_registry/list_for_display') return {entities:[{ei:'sensor.okna',lb:['windows'],di:'device-a'},{ei:'sensor.svet',di:'device-a'}]};
 if(type==='config/device_registry/list') return [{id:'device-a',labels:['important']}];
 throw Error('unexpected registry request');
},callService:async(...args)=>{
 calls.push(args);
 if(mode==='failure') throw Error('private details must not be shown');
 if(mode==='false') return false;
 if(mode==='pending') return await new Promise((resolve,reject)=>{window.finish=resolve;window.fail=reject;});
 return undefined;
}};
customElements.define('nikas-legacy-availability-fixture', NikasDeviceAvailabilityPanel);
window.panel=new NikasDeviceAvailabilityPanel();
panel.panel={config:{parent_route:'/home/overview',integration_version:'0.42.4'}};
panel.hass=hass;document.querySelector('#host').append(panel);
window.ready=true;
</script></html>"""


@pytest.fixture(scope="module")
def browser():
    binary = os.environ.get("NIKAS_CHROMIUM") or shutil.which("chromium")
    with playwright_api.sync_playwright() as tool:
        if not binary and not Path(tool.chromium.executable_path).exists():
            pytest.skip("Install Chromium or set NIKAS_CHROMIUM for browser acceptance")
        browser = tool.chromium.launch(executable_path=binary, args=["--no-sandbox"])
        yield browser
        browser.close()


@pytest.fixture
def page(browser):
    page = browser.new_page(viewport={"width": 393, "height": 852})
    page.clock.install(time=datetime(2026, 9, 15, tzinfo=timezone.utc))
    # Load the shipped bytes from a single blob without resolving dependencies.
    blob = "code => URL.createObjectURL(new Blob([code], {type:'text/javascript'}))"
    source = (FRONTEND / "device-availability-panel.js").read_text(encoding="utf-8")
    module_url = page.evaluate(blob, source)
    page.set_content(HTML.replace('/device-availability-panel.js?build=b011', module_url))
    page.wait_for_function("window.ready === true")
    # Pause only after module startup: a frozen RAF can stall readiness polling.
    # Module startup can exceed a second on CI's first Chromium launch.
    # Pause relative to the installed clock to avoid rewinding it.
    page.clock.pause_at(datetime.fromtimestamp(page.evaluate("Date.now()") / 1000 + 1, tz=timezone.utc))
    yield page
    page.close()


def click_refresh(page):
    page.locator("header #refresh").dispatch_event("click")


def button_state(page):
    return page.locator("header #refresh").evaluate("""button => ({
      disabled:button.disabled, busy:button.getAttribute('aria-busy'),
      label:button.getAttribute('aria-label'),
      icon:button.querySelector('ha-icon').getAttribute('icon'),
      color:getComputedStyle(button.querySelector('ha-icon')).color
    })""")


@pytest.mark.parametrize("width", [320, 359, 360, 393, 560, 768, 1024, 1440])
def test_header_geometry_at_each_host_width(page, width):
    page.set_viewport_size({"width": width, "height": 852})
    assert page.locator("header #menu").count() == 1
    dimensions = page.locator("header").evaluate("""header => {
      const box=e=>{const b=e.getBoundingClientRect();return {x:b.x,y:b.y,w:b.width,h:b.height}};
      const root=header.getRootNode(), title=root.querySelector('#title');
      return {header:box(header),title:box(title),menu:box(root.querySelector('#menu')),
       refresh:box(root.querySelector('#refresh')), rails:getComputedStyle(header).gridTemplateColumns,
       font:getComputedStyle(title.querySelector('strong')).fontSize,
       weight:getComputedStyle(title.querySelector('strong')).fontWeight,
       version:title.querySelector('small').textContent,
       versionFits:title.querySelector('small').scrollWidth<=title.querySelector('small').clientWidth,
       refreshBg:getComputedStyle(root.querySelector('#refresh')).backgroundColor,
       border:getComputedStyle(title).borderRadius,
       overflow:document.documentElement.scrollWidth>innerWidth};
    }""")
    assert dimensions["header"]["h"] == 60
    assert dimensions["header"]["w"] == width
    assert dimensions["title"]["h"] == 52
    assert dimensions["title"]["w"] == min(360, width - 24 - (96 if width < 360 else 104))
    assert abs(dimensions["title"]["x"] + dimensions["title"]["w"] / 2 - width / 2) < 0.1
    for action in ("menu", "refresh"):
        assert dimensions[action]["w"] == 44
        assert dimensions[action]["h"] == 44
    assert dimensions["font"] == ("21px" if width < 360 else "23px")
    assert dimensions["weight"] == "800"
    assert dimensions["version"] == "UI 1.0.0-beta011 · Интеграция 0.42.4"
    assert dimensions["versionFits"]
    assert dimensions["refreshBg"] == "rgb(255, 255, 255)"
    assert dimensions["border"] == "16px"
    assert not dimensions["overflow"]


def test_five_item_footer_fits_narrow_phone(page):
    page.set_viewport_size({"width": 320, "height": 700})
    result = page.locator("nav").evaluate("""nav => ({
      labels:[...nav.querySelectorAll('.tab')].map(button=>button.innerText.trim()),
      widths:[...nav.querySelectorAll('.tab')].map(button=>button.getBoundingClientRect().width),
      navWidth:nav.getBoundingClientRect().width,
      overflow:nav.scrollWidth>nav.clientWidth || document.documentElement.scrollWidth>innerWidth
    })""")
    assert result["labels"] == ["Сводка", "Проблемы", "Устройства", "Ярлыки", "Диагностика"]
    assert max(result["widths"]) - min(result["widths"]) < 0.2
    assert sum(result["widths"]) <= result["navWidth"]
    assert not result["overflow"]


def test_labels_tab_groups_entities_and_preserves_header_on_telemetry(page):
    page.locator('nav [data-tab="labels"]').click()
    page.locator('[data-key="label:id:important"] .device').first.wait_for()
    assert page.locator('[data-key="label:id:important"] .device').count() == 2
    assert page.locator('[data-key="label:id:windows"] .device').count() == 1
    assert page.locator('[data-key="label:unlabeled"] .device').count() == 1
    assert len(page.evaluate("registryCalls")) == 3
    page.locator('nav [data-tab="summary"]').click()
    page.locator('nav [data-tab="labels"]').click()
    page.locator('[data-key="label:id:important"] .device').first.wait_for()
    assert len(page.evaluate("registryCalls")) == 6
    page.evaluate("""() => {
      window.headerBefore = panel.shadowRoot.querySelector('header');
      const updated = {...hass, states: {...hass.states,
        'sensor.entity_availability_okna_group_summary': {
          ...hass.states['sensor.entity_availability_okna_group_summary'],
          attributes: {...hass.states['sensor.entity_availability_okna_group_summary'].attributes,
            offline_entities:['sensor.okna']}
        }
      }};
      panel.hass = updated;
    }""")
    assert page.locator('[data-key="label:id:windows"] .pill').inner_text() == "Недоступно"
    assert page.evaluate("panel.shadowRoot.querySelector('header') === headerBefore")


def test_header_follows_host_not_window_when_sidebar_takes_space(page):
    page.set_viewport_size({"width": 1024, "height": 768})
    page.locator("#host").evaluate("e => {e.style.left='260px';e.style.width='340px'}")
    assert page.locator("header").bounding_box()["width"] == 340
    assert page.locator("header #title strong").evaluate("e=>getComputedStyle(e).fontSize") == "21px"
    assert page.locator("header").bounding_box()["x"] == 260


def test_header_actions_are_wired_and_summary_has_no_duplicate(page):
    assert page.locator("#refresh").count() == 1
    assert page.locator("#content #refresh").count() == 0
    page.locator("header #menu").dispatch_event("click")
    assert page.evaluate("menuEvents") == [{"bubbles": True, "composed": True}]



def test_fast_success_minimum_duration_green_check_and_idle(page):
    click_refresh(page)
    assert button_state(page)["busy"] == "true"
    assert button_state(page)["disabled"]
    page.clock.run_for(899)
    assert button_state(page)["icon"] == "mdi:refresh"
    page.clock.run_for(1)
    assert button_state(page) == {"disabled": False, "busy": "false",
      "label": "Запрос обновления выполнен", "icon": "mdi:check", "color": "rgb(67, 160, 71)"}
    page.clock.run_for(1399)
    assert button_state(page)["icon"] == "mdi:check"
    page.clock.run_for(1)
    assert button_state(page)["label"] == "Обновить"
    assert button_state(page)["icon"] == "mdi:refresh"
    calls = page.evaluate("calls")
    assert calls == [["homeassistant", "update_entity", {"entity_id": [
      "sensor.entity_availability_okna_group_summary", "sensor.entity_availability_other_group_summary",
      "sensor.entity_availability_svet_group_summary"]}]]


def test_slow_refresh_and_duplicate_activation(page):
    page.evaluate("mode='pending'")
    click_refresh(page)
    page.evaluate("panel._refresh(); panel._refresh()")
    page.clock.run_for(2500)
    assert len(page.evaluate("calls")) == 1
    assert button_state(page)["disabled"]
    page.evaluate("finish()")
    assert button_state(page)["icon"] == "mdi:check"


@pytest.mark.parametrize("mode", ["failure", "false", "no_entities", "no_service"])
def test_failures_honor_busy_interval_and_show_visible_safe_error(page, mode):
    page.evaluate("value=>{mode=value;if(value==='no_entities')panel.hass={...hass,states:{}};if(value==='no_service')panel.hass={states}}", mode)
    click_refresh(page)
    page.clock.run_for(899)
    assert button_state(page)["busy"] == "true"
    page.clock.run_for(1)
    assert button_state(page)["icon"] == "mdi:alert-circle-outline"
    assert button_state(page)["color"] == "rgb(229, 57, 53)"
    assert not button_state(page)["disabled"]
    error = page.locator("#refresh-error")
    assert error.is_visible()
    assert "Не удалось обновить данные" in error.inner_text()
    assert "private" not in error.inner_text()
    page.clock.run_for(1400)
    assert button_state(page)["icon"] == "mdi:refresh"


def test_retry_during_result_cancels_previous_timer(page):
    click_refresh(page)
    page.clock.run_for(900)
    page.clock.run_for(500)
    page.evaluate("mode='pending'")
    click_refresh(page)
    page.clock.run_for(2000)
    assert button_state(page)["busy"] == "true"
    assert len(page.evaluate("calls")) == 2
    page.evaluate("finish()")
    assert button_state(page)["icon"] == "mdi:check"
    page.clock.run_for(1399)
    assert button_state(page)["icon"] == "mdi:check"
    page.clock.run_for(1)
    assert button_state(page)["icon"] == "mdi:refresh"


def test_telemetry_and_tabs_keep_header_and_original_result_deadline(page):
    page.evaluate("window.headerBefore=panel.shadowRoot.querySelector('header'); window.refreshBefore=panel.shadowRoot.querySelector('#refresh')")
    click_refresh(page)
    page.clock.run_for(900)
    page.clock.run_for(400)
    page.locator('[data-tab="devices"]').dispatch_event("click")
    page.evaluate("panel.hass={...hass}")
    page.locator('[data-tab="diagnostics"]').dispatch_event("click")
    assert page.evaluate("headerBefore===panel.shadowRoot.querySelector('header') && refreshBefore===panel.shadowRoot.querySelector('#refresh')")
    assert button_state(page)["icon"] == "mdi:check"
    page.clock.run_for(1000)
    assert button_state(page)["icon"] == "mdi:refresh"


def test_refresh_preserves_content_scroll_zoom_and_truthful_status(page):
    page.evaluate("""() => {
      const r=panel.shadowRoot;window.contentBefore=r.querySelector('#content').innerHTML;
      window.heroBefore=r.querySelector('.hero');r.querySelector('#viewport').scrollTop=120;
      window.scrollBefore=r.querySelector('#viewport').scrollTop;
      panel._zoom=1.2;r.querySelector('#canvas').style.transform='scale(1.2)';
    }""")
    click_refresh(page)
    page.clock.run_for(2300)
    assert page.evaluate("heroBefore===panel.shadowRoot.querySelector('.hero')")
    assert page.evaluate("contentBefore===panel.shadowRoot.querySelector('#content').innerHTML")
    assert page.evaluate("scrollBefore===panel.shadowRoot.querySelector('#viewport').scrollTop")
    assert page.evaluate("panel._zoom") == 1.2
    assert page.evaluate("panel._snapshot.status") == "problem"


def test_reduced_motion_has_static_busy_state_and_keyboard_works(page):
    page.emulate_media(reduced_motion="reduce")
    page.evaluate("mode='pending'")
    page.locator("header #refresh").focus()
    page.keyboard.press("Enter")
    assert button_state(page)["busy"] == "true"
    assert page.locator("header #refresh ha-icon").evaluate("e=>getComputedStyle(e).animationName") == "none"
    assert len(page.evaluate("calls")) == 1


def test_disconnect_ignores_late_completion(page):
    page.evaluate("mode='pending'")
    click_refresh(page)
    page.evaluate("""() => {
      panel.remove();window.lateWrites=0;
      new MutationObserver(records=>lateWrites+=records.length).observe(panel.shadowRoot,{subtree:true,attributes:true,childList:true,characterData:true});
    }""")
    page.evaluate("finish()")
    page.clock.run_for(5000)
    assert page.evaluate("lateWrites") == 0
    assert page.evaluate("panel._refreshTimer") is None
    assert page.evaluate("panel._refreshState") == "idle"


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_beta004_refresh_uses_normative_theme_surface(page, theme):
    if theme == "dark":
        page.evaluate("document.documentElement.style.setProperty('--card-background-color','#242424')")
    result = page.locator("header #refresh").evaluate("""b => {
      const s=getComputedStyle(b), i=b.querySelector('ha-icon');
      return {bg:s.backgroundColor,color:getComputedStyle(i).color,
       radius:s.borderRadius,shadow:s.boxShadow,border:s.borderTopWidth};
    }""")
    assert result["bg"] == ("rgb(255, 255, 255)" if theme == "light" else "rgb(36, 36, 36)")
    assert result["color"] == "rgb(3, 169, 217)"
    assert result["radius"] == "16px"
    assert result["border"] == "1px"
    assert "7px 20px" in result["shadow"]


@pytest.mark.parametrize("width", [320, 359, 360, 393, 430, 560, 1024])
def test_beta004_title_never_overflows_or_uses_wifi(page, width):
    page.set_viewport_size({"width":width,"height":852})
    assert page.locator("#title ha-icon").count() == 0
    result = page.locator("#title strong").evaluate("""e => ({
      width:e.clientWidth, textWidth:e.scrollWidth, text:e.innerText,
      titleLabel:e.closest('button').getAttribute('aria-label')})""")
    assert result["textWidth"] <= result["width"]
    assert result["text"] in ("Доступность", "Доступность устройств")
    assert "Доступность устройств" in result["titleLabel"]


def update_group(page, **changes):
    page.evaluate("""changes => {
      const k='sensor.entity_availability_okna_group_summary';
      states[k]={...states[k],attributes:{...states[k].attributes,...changes}};
      panel.hass={...hass,states:{...states}};
    }""", changes)


def remember_devices(page):
    page.locator('[data-tab="devices"]').dispatch_event("click")
    page.evaluate("""() => {
      const r=panel.shadowRoot;
      window.groupBefore=r.querySelector('#group-filter');
      window.conditionBefore=r.querySelector('#condition-filter');
      window.searchBefore=r.querySelector('#search');
      window.optionsBefore=[...groupBefore.options];
      window.rowBefore=r.querySelector('.device[data-entity="sensor.okna"]');
    }""")


@pytest.mark.parametrize("control", ["group-filter", "condition-filter"])
def test_beta004_focused_select_survives_real_telemetry(page, control):
    remember_devices(page)
    page.locator('#'+control).focus()
    update_group(page, online=10,offline=2,display_names={"sensor.okna":"Окна обновлены"})
    assert page.evaluate("groupBefore===panel.shadowRoot.querySelector('#group-filter')")
    assert page.evaluate("conditionBefore===panel.shadowRoot.querySelector('#condition-filter')")
    assert page.evaluate("optionsBefore.every((node,i)=>node===groupBefore.options[i])")
    assert page.evaluate("rowBefore===panel.shadowRoot.querySelector('.device[data-entity=\"sensor.okna\"]')")
    assert page.locator('#'+control).evaluate("e=>e.getRootNode().activeElement===e")
    assert "Окна обновлены" in page.locator('.device[data-entity="sensor.okna"]').inner_text()
    page.locator("#group-filter").select_option("okna")
    assert page.locator(".device").count() == 1


def test_beta004_search_preserves_node_focus_caret_and_filters_on_telemetry(page):
    remember_devices(page)
    search=page.locator('#search')
    search.focus()
    search.fill("Окна")
    search.evaluate("e=>e.setSelectionRange(1,3)")
    update_group(page, online=10,offline=2)
    assert page.evaluate("searchBefore===panel.shadowRoot.querySelector('#search')")
    assert search.input_value() == "Окна"
    assert search.evaluate("e=>[e.selectionStart,e.selectionEnd]") == [1,3]
    assert search.evaluate("e=>e.getRootNode().activeElement===e")
    assert page.locator('.device').count() == 1


def test_beta004_select_options_are_deferred_while_open_and_synced_after_blur(page):
    remember_devices(page)
    page.locator('#group-filter').focus()
    page.evaluate("""() => {
      states['sensor.entity_availability_new_group_summary']={state:'1',attributes:{
       group_name:'Новая группа', total_entities:1,online:1,entities:['sensor.new']}};
      panel.hass={...hass,states:{...states}};
    }""")
    assert page.evaluate("optionsBefore.every((node,i)=>node===groupBefore.options[i])")
    assert page.locator('#group-filter option[value="new"]').count() == 0
    page.locator('#search').focus()
    assert page.locator('#group-filter option[value="new"]').count() == 1
    page.locator('#group-filter').select_option('new')
    assert page.locator('.device[data-entity="sensor.new"]').count() == 1


def test_beta004_unrelated_hass_updates_produce_no_work_dom_writes(page):
    remember_devices(page)
    page.evaluate("""() => {
      window.workWrites=0;
      window.observer=new MutationObserver(rs=>workWrites+=rs.length);
      observer.observe(panel.shadowRoot.querySelector('#content'),{
       childList:true,subtree:true,attributes:true,characterData:true});
      for(let i=0;i<50;i++)panel.hass={...hass,states:{...states,'sensor.unrelated':{state:String(i)}}};
    }""")
    assert page.evaluate("workWrites") == 0


def test_beta004_long_summary_preserves_cards_scroll_and_updates_counts(page):
    page.evaluate("""() => {
      for(let i=0;i<15;i++)states[`sensor.entity_availability_extra${i}_group_summary`]={
       state:'1',attributes:{group_name:`Группа ${i}`,online:1,total_entities:1,entities:[]}};
      panel.hass={...hass,states:{...states}};
      const r=panel.shadowRoot, v=r.querySelector('#viewport');
      v.scrollTop=450;window.scrollBefore=v.scrollTop;
      window.heroBefore=r.querySelector('.hero');window.groupsBefore=r.querySelector('.groups');
      window.cardsBefore=[...groupsBefore.children];
      window.cardTops=cardsBefore.map(c=>c.getBoundingClientRect().top);
      window.scrollWrites=0;
      const descriptor=Object.getOwnPropertyDescriptor(Element.prototype,'scrollTop');
      Object.defineProperty(v,'scrollTop',{get(){return descriptor.get.call(this)},set(x){scrollWrites++;descriptor.set.call(this,x)}});
    }""")
    assert page.evaluate("scrollBefore") > 0
    # Recovery changes the model's sort order. Mounted groups must not move.
    update_group(page, online=12, offline=0)
    assert page.evaluate("heroBefore===panel.shadowRoot.querySelector('.hero')")
    assert page.evaluate("groupsBefore===panel.shadowRoot.querySelector('.groups')")
    assert page.evaluate("cardsBefore.every((c,i)=>c===groupsBefore.children[i])")
    assert page.evaluate("cardTops.every((y,i)=>Math.abs(y-cardsBefore[i].getBoundingClientRect().top)<1)")
    assert page.evaluate("scrollBefore===panel.shadowRoot.querySelector('#viewport').scrollTop")
    assert page.evaluate("scrollWrites") == 0
    assert page.locator('.hero h2').inner_text() == 'Всё доступно'
    assert page.locator('.stat').nth(2).locator('b').inner_text() == '0'


def test_beta004_same_tab_click_does_not_scroll_to_top(page):
    page.evaluate("panel.shadowRoot.querySelector('#viewport').scrollTop=100;window.before=panel.shadowRoot.querySelector('#viewport').scrollTop")
    page.locator('[data-tab="summary"]').dispatch_event('click')
    assert page.evaluate("before===panel.shadowRoot.querySelector('#viewport').scrollTop")


def test_beta004_device_label_and_metadata_are_separate_lines(page):
    remember_devices(page)
    result = page.locator('.device').first.evaluate("""row=>({
      name:row.querySelector('.device-name').getBoundingClientRect().bottom,
      sub:row.querySelector('.device-sub').getBoundingClientRect().top})""")
    assert result['sub'] >= result['name']


def test_registered_native_diagnostics_on_phone_and_desktop(page):
    page.evaluate("""() => {
      const current = document.querySelector('#host');
      const p = document.createElement('nikas-device-availability-panel');
      p.hass = {
        connected:true,
        states:{'binary_sensor.yard_door':{state:'unavailable',attributes:{friendly_name:'Дверь теплицы'}},
                'sensor.outside':{state:'unknown',attributes:{friendly_name:'Улица'}}},
        entities:{'binary_sensor.yard_door':{device_id:'d'}},
        devices:{d:{name:'Датчик двери',area_id:'yard'}}, areas:{yard:{name:'Двор'}},
        callWS:async ({type}) => ({
          'get_states':[],
          'config/label_registry/list':[{label_id:'outside',name:'Уличное оборудование'}],
          'config/entity_registry/list_for_display':{entities:[{ei:'binary_sensor.yard_door',di:'d',lb:['outside']}]},
          'config/device_registry/list':[{id:'d',labels:[]}],
        })[type],
      };
      current.replaceChildren(p);
    }""")
    diag = page.locator("nikas-device-availability-panel")
    diag.locator("nav").get_by_role("button", name="Проблемы").click()
    assert diag.get_by_text("Устройства с проблемными состояниями").is_visible()
    assert diag.get_by_role("heading", name="Сущности без устройства").is_visible()
    assert diag.get_by_text("1 неизвестно", exact=True).is_visible()
    page.get_by_role("button", name="Устройства").click()
    page.get_by_role("searchbox").fill("Датчик двери")
    assert diag.get_by_text("Дверь теплицы", exact=True).is_visible()
    assert diag.locator(".device").count() == 1
    page.get_by_role("button", name="Ярлыки").click()
    diag.get_by_text("Уличное оборудование", exact=True).wait_for()
    for width in (320, 430, 1440):
        page.set_viewport_size({"width":width,"height":852})
        page.wait_for_function("""mode => document.querySelector('nikas-device-availability-panel')
          .shadowRoot.querySelector('.native').dataset.mode === mode""",
          arg="phone" if width < 850 else "desktop")
        boxes = diag.evaluate("""e=> {
            const r=e.shadowRoot, n=r.querySelector('nav'), v=r.querySelector('main');
            return {nav: n.getBoundingClientRect().y, main: v.getBoundingClientRect().y,
                fit: n.scrollWidth <= n.clientWidth};
        }""")
        assert boxes["fit"]
        assert (boxes["nav"] > boxes["main"]) == (width < 850)


def test_registered_native_waits_for_exclusion_registries_at_cold_load(page):
    page.evaluate("""() => {
      const current = document.querySelector('#host');
      const p = document.createElement('nikas-device-availability-panel');
      window.diagnostics = p;
      window.cold = {
        connected:true,
        states:{'media_player.tv':{state:'unavailable',attributes:{friendly_name:'Телевизор'}},
                'sensor.door':{state:'unavailable',attributes:{friendly_name:'Дверь'}},
                'sensor.unregistered':{state:'on',attributes:{friendly_name:'Датчик без реестра'}}},
        entities:null, devices:null,
      };
      p.hass = cold;
      current.replaceChildren(p);
    }""")
    diag = page.locator("nikas-device-availability-panel")
    warning = diag.get_by_text("Ярлыки ещё не загружены", exact=True)
    assert warning.is_visible()
    assert diag.locator(".stats .stat").count() == 1
    diag.locator("nav").get_by_role("button", name="Проблемы").click()
    assert warning.is_visible()
    assert diag.locator(".problem-count").count() == 0
    page.evaluate("""diagnostics.hass={...cold,entities:{
       'media_player.tv':{device_id:'tv'},'sensor.registry_only':{device_id:'tv'}}}""")
    assert warning.is_visible()
    assert diag.locator(".problem-count").count() == 0
    page.get_by_role("button", name="Устройства").click()
    assert warning.is_visible()
    assert diag.get_by_text("Датчик без реестра", exact=True).is_visible()
    assert not diag.get_by_text("sensor.registry_only", exact=False).is_visible()
    page.evaluate("""diagnostics.hass={...diagnostics.hass,devices:{tv:{labels:['watchdog_ignore']}}}""")
    diag.locator("nav").get_by_role("button", name="Проблемы").click()
    assert not warning.is_visible()
    assert diag.locator(".problem-standalone .problem-count").all_text_contents() == ["1"]
    assert diag.locator(".problem-standalone summary").get_by_text("Дверь", exact=True).is_visible()
    assert diag.locator(".problem-reference summary").get_by_text("Телевизор", exact=True).is_visible()


def test_native_summary_header_uses_electricity_layout_and_functional_modes(page):
    page.evaluate("""() => {
      const current = document.querySelector('#host');
      const p = document.createElement('nikas-device-availability-panel');
      window.diagnostics = p;
      p.hass={connected:true,entities:{},devices:{},states:{'sensor.fixture':{state:'unavailable'}}};
      current.replaceChildren(p);
    }""")
    diag = page.locator("nikas-device-availability-panel")
    hero = diag.locator(".native-overview")
    assert hero.get_by_role("heading", name="Состояние устройств").is_visible()
    assert hero.get_by_role("img", name="Схема диагностики").is_visible()
    phone = hero.get_by_role("button", name="Телефон")
    pc = hero.get_by_role("button", name="ПК")
    for button in (phone, pc):
        assert not button.text_content().strip()
        assert button.locator("ha-icon").count() == 1
        assert button.bounding_box()["width"] >= 44
        assert button.bounding_box()["height"] >= 44
    assert phone.get_attribute("aria-pressed") == "true"
    for width in (320, 430):
        page.set_viewport_size({"width":width,"height":852})
        measure = hero.evaluate("""h=>{
          const title=h.querySelector('h2').getBoundingClientRect();
          const art=h.querySelector('[role=img]').getBoundingClientRect();
          const actions=h.querySelector('.overview-actions').getBoundingClientRect();
          return {fit:h.scrollWidth<=h.clientWidth, title:title.right, artLeft:art.left,
            artRight:art.right, controls:actions.left, width:art.width, height:art.height};
        }""")
        assert measure["fit"]
        assert measure["title"] <= measure["artLeft"] < measure["artRight"] <= measure["controls"]
        assert measure["width"] == measure["height"]
    pc.click()
    assert pc.get_attribute("aria-pressed") == "true"
    assert diag.locator("nav").bounding_box()["y"] < diag.locator("main").bounding_box()["y"]
    pc.click()
    assert phone.get_attribute("aria-pressed") == "true"
    assert diag.locator("nav").bounding_box()["y"] > diag.locator("main").bounding_box()["y"]
    hero.get_by_role("button", name="Проблемы").click()
    assert diag.get_by_role("heading", name="Сущности без устройства").is_visible()
    diag.locator("nav").get_by_role("button", name="Сводка").click()
    assert phone.get_attribute("aria-pressed") == "true"
    page.set_viewport_size({"width":1440,"height":852})
    page.wait_for_function("""() => document.querySelector('nikas-device-availability-panel')
      .shadowRoot.querySelector('.native').dataset.mode === 'desktop'""")
    assert pc.get_attribute("aria-pressed") == "true"
    assert diag.locator("nav").bounding_box()["y"] < diag.locator("main").bounding_box()["y"]


def test_native_problems_group_real_device_ids_and_keep_details_on_update(page):
    page.set_viewport_size({"width": 320, "height": 740})
    page.evaluate("""() => {
      const current = document.querySelector('#host');
      const p = document.createElement('nikas-device-availability-panel');
      window.diagnostics = p;
      window.fixture = {
        connected:true,
        states:{
          'binary_sensor.door':{state:'unavailable',attributes:{friendly_name:'Контакт'}},
          'sensor.door_battery':{state:'unavailable',attributes:{friendly_name:'Батарея'}},
          'sensor.door_voltage':{state:'unknown',attributes:{friendly_name:'Напряжение'}},
          'sensor.second':{state:'unavailable',attributes:{friendly_name:'Другой контакт'}},
          'sensor.unassigned':{state:'unknown',attributes:{friendly_name:'Дверь в теплицу'}},
          'sensor.reference':{state:'unavailable',attributes:{friendly_name:'Справочный параметр'}},
          'sensor.only_reference':{state:'unavailable',attributes:{friendly_name:'Телевизор'}},
        },
        entities:{
          'binary_sensor.door':{device_id:'door'},
          'sensor.door_battery':{device_id:'door'},
          'sensor.door_voltage':{device_id:'door'},
          'sensor.second':{device_id:'different-door'},
          'sensor.reference':{device_id:'door',labels:['watchdog_ignore']},
          'sensor.only_reference':{device_id:'tv'},
        },
        devices:{door:{name_by_user:'Дверь в теплицу',area_id:'greenhouse'},
          'different-door':{name:'Дверь в теплицу',area_id:'greenhouse'},
          tv:{name:'Телевизор',labels:['watchdog_ignore']}},
        areas:{greenhouse:{name:'17 - Теплица'}},
      };
      window.moreInfo = [];
      p.addEventListener('hass-more-info', event => moreInfo.push(event.detail.entityId));
      p.hass=fixture;
      current.replaceChildren(p);
    }""")
    diag = page.locator("nikas-device-availability-panel")
    diag.locator("nav").get_by_role("button", name="Проблемы").click()
    door = diag.locator('details[data-key="problem-device:door"]')
    assert door.count() == 1
    assert diag.locator(".problem-section .problem-device").count() == 2  # same name, separate IDs
    assert diag.locator(".problem-section .problem-count").inner_text() == "2"
    assert diag.locator('details[data-key="problem-entity:sensor.unassigned"]').count() == 1
    assert diag.locator(".problem-reference .problem-device").count() == 1
    summary = door.locator("summary")
    assert "17 - Теплица" in summary.inner_text()
    assert "2 недоступно" in summary.inner_text()
    assert "1 неизвестно" in summary.inner_text()
    assert not door.get_by_text("Батарея", exact=True).is_visible()
    assert door.evaluate("e=>e.scrollWidth <= e.clientWidth")
    summary.focus()
    page.keyboard.press("Enter")
    assert door.get_by_text("Батарея", exact=True).is_visible()
    assert door.get_by_text("Напряжение", exact=True).is_visible()
    assert door.get_by_text("Справочный параметр", exact=True).is_visible()
    door.locator('[data-entity="sensor.door_battery"]').click()
    assert page.evaluate("moreInfo") == ["sensor.door_battery"]
    # Highest severity changes while the device is open: keep the same card and state.
    page.evaluate("""() => {
      window.savedCard = diagnostics.shadowRoot.querySelector('[data-key="problem-device:door"]');
      const states = {...fixture.states};
      states['sensor.door_battery']={...states['sensor.door_battery'],state:'on'};
      states['binary_sensor.door']={...states['binary_sensor.door'],state:'on'};
      diagnostics.hass={...fixture,states};
    }""")
    assert door.evaluate("e=>e===window.savedCard && e.open")
    assert "1 неизвестно" in summary.inner_text()
    assert "недоступно" not in summary.inner_text()
    assert door.locator('[data-entity="sensor.door_battery"]').count() == 0
    assert door.get_by_text("Напряжение", exact=True).is_visible()
    for width in (430, 1440):
        page.set_viewport_size({"width":width,"height":852})
        assert door.evaluate("e=>e.scrollWidth <= e.clientWidth")


def test_native_mobile_footer_matches_reference_and_summary_uses_full_width(page):
    page.evaluate("""() => {
      const current = document.querySelector('#host');
      const p = document.createElement('nikas-device-availability-panel');
      p.hass={connected:true,entities:{},devices:{},states:{'sensor.fixture':{state:'unavailable'}}};
      current.replaceChildren(p);
    }""")
    diag = page.locator("nikas-device-availability-panel")
    for width in (320, 393, 430):
        page.set_viewport_size({"width":width,"height":852})
        buttons = diag.locator("nav .tab")
        geometry = buttons.evaluate_all("""buttons=>buttons.map(b=>{
          const s=getComputedStyle(b), label=b.querySelector('span');
          return [label.scrollWidth<=label.clientWidth, s.borderStyle, s.borderColor,
                  b.getBoundingClientRect().height, b.getBoundingClientRect().width];
        })""")
        assert len(geometry) == 5
        assert all(fits and border == "solid" and height >= 44 and width >= 44
                   for fits, border, color, height, width in geometry)
        assert geometry[0][2] != geometry[1][2]
        stats = diag.locator(".stats")
        reference = stats.locator(".stat").last
        assert abs(reference.bounding_box()["width"] - stats.bounding_box()["width"]) < 1
        assert reference.bounding_box()["height"] < stats.locator(".stat").first.bounding_box()["height"]
    diag.locator("nav").get_by_role("button", name="Проблемы").click()
    assert diag.get_by_role("heading", name="Сущности без устройства").is_visible()
