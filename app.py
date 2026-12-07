# -*- coding: utf-8 -*-
"""日翊大肚倉醫藥配送系統（Streamlit 版）

功能與原 React 版相同：登入權限、運務士專區（時間箱數／拍照／簽名）、配送彙整表、手輸專區、
查詢區（含照片與簽名查詢下載）、車輛與排程設定（新增專車詢問開始日期）、雲端多人同步。
"""
from __future__ import annotations

import copy
import hashlib
import hmac
import io
import time
import uuid
import zipfile

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from core import logic as L
from core import media as M
from core.store import make_store

st.set_page_config(page_title="日翊大肚倉醫藥配送", page_icon="🚚", layout="wide", initial_sidebar_state="collapsed")

SIGNATURE_PAD = components.declare_component(
    "signature_pad", path=__import__("os").path.join(__import__("os").path.dirname(__file__), "components", "signature_pad"))

CSS = """
<style>
.block-container { padding-top: 1.2rem; padding-bottom: 4rem; max-width: 1400px; }
div[data-testid="stTextInput"] input, div[data-testid="stNumberInput"] input,
div[data-testid="stDateInput"] input, div[data-baseweb="select"] > div { min-height: 50px; font-size: 18px; }
div.stButton > button, div[data-testid="stFormSubmitButton"] > button, div.stDownloadButton > button {
  min-height: 52px; font-size: 18px; font-weight: 800; border-radius: 14px; }
div[data-testid="stCameraInput"] button { min-height: 52px; }
.chip { display:inline-block; padding:4px 12px; border-radius:999px; font-weight:700; font-size:14px; margin-right:6px; }
.chip-n { background:#fef3c7; color:#92400e; } .chip-g { background:#e0f2fe; color:#075985; }
.chip-ok { background:#d1fae5; color:#065f46; } .chip-warn { background:#ffe4e6; color:#9f1239; }
.sec { background:#1e293b; color:#fff; padding:10px 16px; border-radius:14px; font-size:20px; font-weight:800; margin:18px 0 10px; }
.sec-n { background:#b45309; } .sec-g { background:#0369a1; }
.big { font-size:20px; font-weight:800; }
.note { color:#64748b; font-size:13px; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ====================================================================== 基礎
@st.cache_resource(show_spinner=False)
def get_store():
    return make_store(st.secrets)


store = get_store()


def secret_key() -> str:
    try:
        return str(st.secrets.get("app_secret", "pharma-default-secret"))
    except Exception:
        return "pharma-default-secret"


def make_token(identity: str, pwd: str) -> str:
    sig = hmac.new(secret_key().encode(), f"{identity}|{pwd}".encode(), hashlib.sha256).hexdigest()[:24]
    return f"{identity}.{sig}"


def session_from_token(tok: str):
    """重新整理網頁後免重新登入：用簽章比對所有合法密碼。"""
    try:
        identity, sig = tok.rsplit(".", 1)
    except ValueError:
        return None
    cands = ["888"] + [str(b + i) for base in L.VEHICLE_PASSWORD_BASE.values() for b in base.values() for i in range(9)]
    for pwd in cands:
        s = L.authenticate(identity, pwd)
        if s and hmac.compare_digest(make_token(identity, pwd), f"{identity}.{sig}"):
            return s
    return None


def ss():
    return st.session_state


if "session" not in ss():
    ss().session = None
    tok = st.query_params.get("t")
    if tok:
        ss().session = session_from_token(tok)

session = ss().session


def is_admin() -> bool:
    return bool(session and session["role"] == "admin")


def load_config():
    cfgs, hdr = store.get_config()
    return cfgs, hdr


def toast(msg, icon="✅"):
    st.toast(msg, icon=icon)


def km_sync(metrics_list):
    """背景補查實際道路里程（查到的結果會同步雲端快取，之後不再重複查）。"""
    if "km_loaded" not in ss():
        try:
            L.ROAD_KM_CACHE.update(store.get_km_cache())
        except Exception:
            pass
        ss().km_loaded = True
    failed = ss().setdefault("km_failed", {})
    pending = {}
    for m in metrics_list:
        if m["mileageSource"] == "estimate" and m["mileageChainKey"]:
            kid = L.km_id(m["mileageChainKey"])
            if kid not in L.ROAD_KM_CACHE and time.time() - failed.get(kid, 0) > 300:
                pending[kid] = m["mileageNodes"]
    changed = False
    for kid, nodes in list(pending.items())[:4]:
        km = L.fetch_road_km(nodes)
        if km is None:
            failed[kid] = time.time()
        else:
            L.ROAD_KM_CACHE[kid] = km
            try:
                store.put_km(kid, km)
            except Exception:
                pass
            changed = True
    return changed


# ====================================================================== 登入畫面
def in_app_browser() -> str:
    """偵測 LINE / Facebook / Instagram 等 App 內建瀏覽器（常擋相機與檔案選取）。"""
    try:
        ua = st.context.headers.get("User-Agent", "") or ""
    except Exception:
        return ""
    import re as _re
    for pat, name in ((r"\bLine/", "LINE"), (r"FBAN|FBAV|FB_IAB", "Facebook"), (r"Instagram", "Instagram"), (r"MicroMessenger", "微信")):
        if _re.search(pat, ua, _re.I):
            return name
    return ""


def numeric_keypad_hack():
    """讓手機點密碼欄時直接跳出數字鍵盤。"""
    components.html("""<script>
    (function(){var d=window.parent.document;function f(){d.querySelectorAll('input[type=password]').forEach(function(i){i.setAttribute('inputmode','numeric');i.setAttribute('pattern','[0-9]*');i.setAttribute('autocomplete','off');});}
    f();new MutationObserver(f).observe(d.body,{childList:true,subtree:true});})();
    </script>""", height=0)


def login_screen():
    numeric_keypad_hack()
    st.markdown("<h1 style='text-align:center;font-size:34px'>🚚 日翊大肚倉醫藥配送入口</h1>", unsafe_allow_html=True)
    left, mid, right = st.columns([1, 2, 1])
    with mid:
        with st.form("login"):
            ident = st.selectbox("身份", L.LOGIN_IDENTITIES, index=None, placeholder="請選擇登入身份")
            pwd = st.text_input("密碼", type="password", placeholder="請登入密碼", max_chars=6)
            st.caption("手機輸入數字密碼；右側眼睛圖示可顯示／隱藏密碼")
            ok = st.form_submit_button("登入", width="stretch", type="primary")
        if ok:
            if not ident:
                st.error("請先選擇登入身份")
            elif not pwd:
                st.error("請輸入登入密碼")
            else:
                s = L.authenticate(ident, pwd)
                if not s:
                    st.error("身份或密碼錯誤，請重新輸入")
                else:
                    ss().session = s
                    st.query_params["t"] = make_token(ident, pwd.strip())
                    ss().nav = "運務士專區" if s["role"] != "admin" else "配送彙整表"
                    st.rerun()
        st.caption("☁ 雲端同步（Firestore）" if store.kind == "cloud" else "⚠ 本機模式：尚未設定雲端金鑰，資料不會多人同步")


if not session:
    login_screen()
    st.stop()


# ====================================================================== 共用：資料存取
cfgs, headers = load_config()
TODAY = L.today_taipei()


def get_routes(date_str, wh):
    saved = store.read_day(date_str, wh)
    return L.filter_routes_for_session(L.resolve_routes(date_str, wh, saved, cfgs[wh]), session)


def mutate_route(date_str, wh, route_id, fn):
    """只修改指定路線（交易：讀雲端最新 → 修改 → 寫回），不覆蓋別人同時存的其他路線。"""
    def apply(routes):
        return [fn(r) if r["id"] == route_id else r for r in routes]
    return store.mutate_day(date_str, wh, cfgs[wh], apply, by=session["label"])


def mutate_routes(date_str, wh, fn):
    return store.mutate_day(date_str, wh, cfgs[wh], fn, by=session["label"])


def vehicle_chip(m):
    cls = "chip-n" if m["isNormal"] else "chip-g"
    return cls


def route_title(r, m):
    plate = m["vehicleMeta"].get("plate")
    who = f"（{plate}・{m['vehicleMeta'].get('driver') or ''}）" if plate else ""
    return f"路線 {r['routeNo']}・{r['vehicleType']}{who}"


def to_int_str(v):
    if v is None or (isinstance(v, float) and pd.isna(v)) or v == "":
        return ""
    try:
        f = float(v)
        return str(int(f)) if f == int(f) else str(f)
    except (TypeError, ValueError):
        return str(v)


def stores_df(stores):
    rows = []
    for s in stores:
        row = {"id": s["id"], "name": s.get("name", ""), "arriveTime": s.get("arriveTime", "")}
        for k in ("boxes", "exposedBoxes", "transferBoxes", "otherBoxes", "recycleBoxes"):
            v = s.get(k)
            row[k] = float(L.num(v)) if v not in ("", None) else None
        rows.append(row)
    df = pd.DataFrame(rows, columns=["id"] + L.STORE_FIELDS)
    for c in ("boxes", "exposedBoxes", "transferBoxes", "otherBoxes", "recycleBoxes"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


STORE_COLCFG = {
    "id": None,
    "name": st.column_config.TextColumn("藥局店名", width="medium"),
    "arriveTime": st.column_config.TextColumn("到店時間", help="輸入 4 碼如 0830 會自動轉 08:30", width="small"),
    "boxes": st.column_config.NumberColumn("箱數", min_value=0, step=1, format="%d", width="small"),
    "exposedBoxes": st.column_config.NumberColumn("外露箱數", min_value=0, step=1, format="%d", width="small"),
    "transferBoxes": st.column_config.NumberColumn("調撥箱數", min_value=0, step=1, format="%d", width="small"),
    "otherBoxes": st.column_config.NumberColumn("其他", min_value=0, step=1, format="%d", width="small"),
    "recycleBoxes": st.column_config.NumberColumn("回收", help="回收不計入合計箱數", min_value=0, step=1, format="%d", width="small"),
}


def df_to_rows(df):
    rows = {}
    order = []
    for _, r in df.iterrows():
        sid = r.get("id")
        if sid is None or (isinstance(sid, float) and pd.isna(sid)) or sid == "":
            sid = f"st_{int(time.time() * 1000)}_{uuid.uuid4().hex[:5]}"
        row = {"id": sid, "name": str("" if pd.isna(r["name"]) else r["name"]).strip()}
        row["arriveTime"] = L.normalize_time("" if pd.isna(r["arriveTime"]) else r["arriveTime"])
        for k in ("boxes", "exposedBoxes", "transferBoxes", "otherBoxes", "recycleBoxes"):
            row[k] = to_int_str(r[k])
        rows[sid] = row
        order.append(sid)
    return rows, order


def merge_store_changes(fresh_stores, orig_rows, new_rows, new_order):
    """三方合併：只套用「這位使用者實際改的格子／新增／刪除」，不蓋掉別人同時改的其他格子。"""
    out = []
    by_id = {s["id"]: dict(s) for s in fresh_stores}
    for s in fresh_stores:
        sid = s["id"]
        if sid in orig_rows and sid not in new_rows:
            continue  # 使用者刪除了這列
        cur = dict(s)
        if sid in orig_rows and sid in new_rows:
            for k in L.STORE_FIELDS:
                if str(orig_rows[sid].get(k, "")) != str(new_rows[sid].get(k, "")):
                    cur[k] = new_rows[sid][k]
        out.append(cur)
    for sid in new_order:
        if sid not in orig_rows and sid not in by_id:
            row = {k: v for k, v in new_rows[sid].items()}
            out.append({**L.new_store(sid), **row})
    return out


def first_store_sync(old_stores, new_stores, route, explicit_first_changed):
    """第一家店填入「到店時間」→ 自動帶入「至第一店時間」。"""
    if explicit_first_changed or not new_stores:
        return route
    old_first = old_stores[0] if old_stores else None
    new_first = new_stores[0]
    new_t = str(new_first.get("arriveTime") or "").strip()
    if not new_t:
        return route
    if old_first is None or old_first["id"] != new_first["id"] or str(old_first.get("arriveTime") or "") != new_t:
        route = dict(route, arriveFirstStore=new_t)
    return route


TIME_FIELDS_NORMAL = [("departTime", "出發時間"), ("arriveFirstStore", "至第一店時間"), ("returnDaduTime", "返回大肚倉")]
TIME_FIELDS_GDP = [("departTime", "出發時間"), ("arriveXiushui", "至秀水"), ("departXiushui", "秀水出發"),
                   ("arriveFirstStore", "至第一店時間"), ("returnDaduTime", "返回大肚倉")]


def route_entry_form(date_str, wh, route, metrics, ver_key, admin_extras=False):
    """① 時間與箱數登錄（常溫／GDP 版面不同）；運務士專區與手輸專區共用，儲存後兩邊同步。"""
    rid = route["id"]
    ver = ss().get(f"ver_{rid}", 0)
    fields = TIME_FIELDS_NORMAL if metrics["isNormal"] else TIME_FIELDS_GDP
    orig_stores = route.get("stores", [])
    with st.form(f"form_{ver_key}_{rid}_{ver}"):
        st.markdown("**行車時間**（輸入 4 碼數字，如 0830 會自動轉為 08:30）")
        cols = st.columns(len(fields))
        newvals = {}
        for col, (key, label) in zip(cols, fields):
            hint = ""
            if key == "arriveXiushui":
                hint = f"工時 {metrics['toXiushuiStr']}"
            if key == "arriveFirstStore":
                hint = f"工時 {metrics['toFirstStoreStr'] if metrics['isNormal'] else metrics['xiushuiToFirstStr']}"
            # key 帶入雲端目前值：別人更新該格時，本格自動換成最新值
            newvals[key] = col.text_input(label, value=route.get(key) or "", key=f"t_{rid}_{key}_{ver}_{route.get(key) or ''}",
                                          placeholder="例 0830", help=hint or None)
        st.markdown("**藥局門市到店時間與箱數**（合計 ＝ 箱數＋外露＋調撥＋其他；回收不計入）")
        df0 = stores_df(orig_stores)
        edited = st.data_editor(df0, key=f"ed_{ver_key}_{rid}_{ver}", num_rows="dynamic", hide_index=True,
                                column_config=STORE_COLCFG, width="stretch")
        saved = st.form_submit_button("💾 儲存（同步雲端）", type="primary", width="stretch")
    if saved:
        new_rows, new_order = df_to_rows(edited)
        orig_rows, _ = df_to_rows(df0)
        changed_times = {k: L.normalize_time(v) for k, v in newvals.items() if L.normalize_time(v) != (route.get(k) or "")}

        def fn(r):
            old_stores = copy.deepcopy(r.get("stores", []))
            r = dict(r)
            r["stores"] = merge_store_changes(old_stores, orig_rows, new_rows, new_order)
            r = first_store_sync(old_stores, r["stores"], r, "arriveFirstStore" in changed_times)
            for k, v in changed_times.items():
                r[k] = v
            return r
        mutate_route(date_str, wh, rid, fn)
        ss()[f"ver_{rid}"] = ver + 1
        toast("已儲存並同步雲端")
        st.rerun()


# ====================================================================== 運務士專區
def route_summary_line(m):
    over = "（含爆量加計）" if m["isOverload"] else ""
    return (f"裝載率：{to_int_str(m['actualBoxes'])} / {to_int_str(m['capacity'])} 箱（{m['loadRateStr']}）　"
            f"預估合計工時：{m['totalDurationStr']}　運費：{int(m['freight']):,} 元{over}")


def render_driver(date_str):
    wh_list = L.WAREHOUSES if is_admin() else [session["warehouse"]]
    wh = wh_list[0]
    if is_admin():
        wh = st.radio("倉別", wh_list, index=wh_list.index("正光"), horizontal=True, key="drv_wh")
    routes = get_routes(date_str, wh)
    if not routes:
        st.info("當日尚無您的配送路線" if not is_admin() else "當日預設不出車（尚無配送路線）")
        return
    metrics = {r["id"]: L.compute_metrics(r, cfgs[wh], wh) for r in routes}
    if len(routes) > 1:
        labels = {r["id"]: f"路線 {r['routeNo']}・{r['vehicleType']}" + (f"（{metrics[r['id']]['vehicleMeta'].get('plate')}）" if metrics[r['id']]['vehicleMeta'].get('plate') else "") for r in routes}
        rid = st.radio("選擇路線", [r["id"] for r in routes], format_func=lambda x: labels[x], horizontal=True, key=f"drv_route_{wh}")
    else:
        rid = routes[0]["id"]
    route = next(r for r in routes if r["id"] == rid)
    m = metrics[rid]
    chip = "chip-n" if m["isNormal"] else "chip-g"
    st.markdown(f"<span class='chip {chip}'>{route_title(route, m)}</span>", unsafe_allow_html=True)
    st.caption(route_summary_line(m))

    st.markdown(f"<div class='sec {'sec-n' if m['isNormal'] else 'sec-g'}'>① 時間與箱數登錄</div>", unsafe_allow_html=True)
    route_entry_form(date_str, wh, route, m, "drv")

    st.markdown("<div class='sec'>② 拍照上傳（請選擇對應門市）</div>", unsafe_allow_html=True)
    iab = in_app_browser()
    if iab:
        st.error(f"目前在「{iab}」內建瀏覽器開啟，可能無法拍照或簽名。請點右上角「⋯／分享」→「用 Safari 開啟」或「用 Chrome（Google）開啟」後再使用。")
    render_photos(date_str, wh, route, m)

    st.markdown("<div class='sec'>③ 門市人員簽名</div>", unsafe_allow_html=True)
    render_signatures(date_str, wh, route, m)


def two_tap(key, label, on_confirm, help_=None):
    """兩次點擊確認（避免誤刪）：第一次變「確定刪除？」。"""
    armed = ss().get("armed") == key
    if st.button("確定刪除？" if armed else label, key=f"btn_{key}", type="primary" if armed else "secondary"):
        if armed:
            ss().armed = None
            on_confirm()
            st.rerun()
        else:
            ss().armed = key
            st.rerun()


def render_photos(date_str, wh, route, m):
    base = M.media_base(date_str, wh, route, m["vehicleMeta"], session["label"])
    photos = [p for p in store.list_media("photos", date_str, date_str)
              if p["routeId"] == route["id"] and p["warehouse"] == wh]
    photos.sort(key=lambda p: p.get("createdAt", 0))
    with st.expander("🌐 iPhone 無法拍照／簽名？點此看設定方式"):
        st.markdown(
            "1. 請直接用 **Safari 或 Chrome（Google 瀏覽器）** 開啟本網頁，不要在 LINE、Facebook 等 App 內開啟。\n"
            "2. iPhone「設定」→「Safari」→「相機」→ 選「詢問」或「允許」。\n"
            "3. 第一次按拍照時，跳出「允許使用相機」請按「允許」。\n"
            "4. 若已按過「不允許」：「設定」→「Safari」→「網站設定」→「相機」改為允許。\n"
            "5. 使用 Chrome：「設定」→往下找到「Chrome」→ 開啟「相機」與「照片」權限。\n"
            "6. 也可改用「選擇照片（可多選）」→ 從相簿選取或拍照。")
    store_ids = {s["id"] for s in route.get("stores", [])}
    groups = [(s, f"{i + 1}. {s.get('name') or '（未填店名）'}") for i, s in enumerate(route.get("stores", []))]
    orphans = [p for p in photos if p.get("storeId") not in store_ids]
    if not groups:
        st.info("請先在上方新增藥局店名")
    for store_row, title in groups + ([(None, "其他（未對應門市）")] if orphans else []):
        items = [p for p in photos if (p.get("storeId") == store_row["id"] if store_row else p.get("storeId") not in store_ids)]
        with st.expander(f"{title}　（已上傳 {len(items)} 張）", expanded=bool(store_row) and len(groups) <= 3):
            if store_row:
                nk = ss().setdefault("upn", {}).get(f"{route['id']}_{store_row['id']}", 0)
                c1, c2 = st.columns(2)
                with c1:
                    files = st.file_uploader("📁 選擇照片（可多選／iPhone 可選拍照）", accept_multiple_files=True,
                                             type=["jpg", "jpeg", "png", "heic", "heif", "webp"],
                                             key=f"fu_{route['id']}_{store_row['id']}_{nk}")
                    if files and st.button(f"上傳 {len(files)} 張", key=f"fub_{route['id']}_{store_row['id']}_{nk}", type="primary"):
                        ok = fail = 0
                        last = ""
                        bar = st.progress(0.0, text="上傳中（自動縮小畫素）…")
                        for i, f in enumerate(files):
                            try:
                                comp = M.compress_image(f.getvalue())
                                store.put_media("photos", M.new_photo(base, store_row, comp))
                                ok += 1
                            except Exception as e:  # noqa: BLE001
                                fail += 1
                                last = str(e)
                            bar.progress((i + 1) / len(files), text=f"上傳中 {i + 1} / {len(files)}")
                        ss()["upn"][f"{route['id']}_{store_row['id']}"] = nk + 1
                        toast(f"已上傳 {ok} 張照片並同步雲端" + (f"，{fail} 張失敗（{last}）" if fail else ""))
                        st.rerun()
                with c2:
                    cam = st.camera_input("📷 直接拍照", key=f"cam_{route['id']}_{store_row['id']}_{nk}")
                    if cam is not None and st.button("上傳這張照片", key=f"camb_{route['id']}_{store_row['id']}_{nk}", type="primary"):
                        try:
                            comp = M.compress_image(cam.getvalue())
                            store.put_media("photos", M.new_photo(base, store_row, comp))
                            ss()["upn"][f"{route['id']}_{store_row['id']}"] = nk + 1
                            toast("已上傳 1 張照片並同步雲端")
                            st.rerun()
                        except Exception as e:  # noqa: BLE001
                            st.error(f"上傳失敗：{e}")
            if items:
                cols = st.columns(3)
                for i, p in enumerate(items):
                    with cols[i % 3]:
                        st.image(M.data_url_to_bytes(p["dataUrl"]), caption=f"{M.clock(p['createdAt'])}", width="stretch")
                        two_tap(f"ph_{p['id']}", "刪除", lambda pid=p["id"]: store.delete_media("photos", pid))


def render_signatures(date_str, wh, route, m):
    base = M.media_base(date_str, wh, route, m["vehicleMeta"], session["label"])
    sigs = [s for s in store.list_media("signatures", date_str, date_str)
            if s["routeId"] == route["id"] and s["warehouse"] == wh]
    by_store = {s["storeId"]: s for s in sigs}
    stores = route.get("stores", [])
    st.caption(f"已簽 {sum(1 for s in stores if s['id'] in by_store)} / {len(stores)} 間")
    todo = [s for s in stores if s["id"] not in by_store]
    if todo:
        pick = st.selectbox("選擇要簽名的門市", [s["id"] for s in todo],
                            format_func=lambda sid: next((f"{i + 1}. {s.get('name') or '（未填店名）'}" for i, s in enumerate(stores) if s["id"] == sid), sid),
                            key=f"sigpick_{route['id']}")
        signer = st.text_input("簽名人姓名／職稱（選填）", key=f"signer_{route['id']}")
        val = SIGNATURE_PAD(key=f"pad_{route['id']}_{pick}", default=None)
        handled = ss().setdefault("sig_handled", {})
        if isinstance(val, dict) and val.get("png") and handled.get(f"{route['id']}_{pick}") != val.get("nonce"):
            handled[f"{route['id']}_{pick}"] = val.get("nonce")
            srow = next(s for s in stores if s["id"] == pick)
            store.put_media("signatures", M.new_signature(base, srow, val["png"], signer))
            toast(f"已儲存「{srow.get('name') or '門市'}」簽名")
            st.rerun()
    else:
        st.success("所有門市都已簽名")
    for i, s in enumerate(stores):
        sg = by_store.get(s["id"])
        if not sg:
            continue
        c1, c2 = st.columns([3, 1])
        with c1:
            st.markdown(f"**{i + 1}. {s.get('name') or '（未填店名）'}**　✅ 已簽名　<span class='note'>{M.clock(sg['signedAt'])}"
                        f"{'・' + sg['signerName'] if sg.get('signerName') else ''}</span>", unsafe_allow_html=True)
            st.image(M.data_url_to_bytes(sg["dataUrl"]), width=260)
        with c2:
            two_tap(f"sg_{sg['id']}", "刪除重簽", lambda sid=sg["id"]: store.delete_media("signatures", sid))
    orphan = [s for s in sigs if s["storeId"] not in {x["id"] for x in stores}]
    for sg in orphan:
        st.markdown(f"**{sg.get('storeName') or '（已移除門市）'}**　✅ 已簽名")
        st.image(M.data_url_to_bytes(sg["dataUrl"]), width=220)
        two_tap(f"sg_{sg['id']}", "刪除", lambda sid=sg["id"]: store.delete_media("signatures", sid))


# ====================================================================== 配送彙整表
SUMMARY_COLS = ["routeNo", "vehicleType", "distributor", "capacity", "actualBoxes", "loadRate", "firstStoreTime",
                "lastStoreTime", "workDuration", "stackingDuration", "toFirstStoreDuration", "toXiushuiDuration",
                "xiushuiToFirstDuration", "returnDaduDuration", "unloadingDuration", "totalDuration", "mileage", "freight"]


def render_summary(date_str):
    wh = st.radio("倉別分頁", L.WAREHOUSES, index=L.WAREHOUSES.index("正光"), horizontal=True, key="sum_wh")
    routes = get_routes(date_str, wh)
    ms = [L.compute_metrics(r, cfgs[wh], wh) for r in routes]
    if km_sync(ms):
        ms = [L.compute_metrics(r, cfgs[wh], wh) for r in routes]
    st.markdown(f"**{L.slash(date_str)}（{L.weekday_label(date_str)}）　{wh}　配送彙整表**　<span class='note'>點表格格子可直接修改（清空＝恢復自動計算），按下方「儲存修改」</span>", unsafe_allow_html=True)
    if not routes:
        st.info("當日預設不出車（尚無配送路線）")
    else:
        rows = []
        dist_opts = sorted(set(cfgs[wh].get("distributors", [])) | set(L.BASE_DISTRIBUTORS) | {r.get("distributor") for r in routes if r.get("distributor")})
        for r, m in zip(routes, ms):
            n = m["isNormal"]
            rows.append({
                "routeNo": r["routeNo"], "vehicleType": r["vehicleType"], "distributor": r.get("distributor") or "",
                "capacity": to_int_str(m["capacity"]), "actualBoxes": to_int_str(m["actualBoxes"]), "loadRate": m["loadRateStr"],
                "firstStoreTime": m["firstStoreTime"], "lastStoreTime": m["lastStoreTime"], "workDuration": m["workDurationStr"],
                "stackingDuration": m["stackingStr"], "toFirstStoreDuration": m["toFirstStoreStr"] if n else "—",
                "toXiushuiDuration": "—" if n else m["toXiushuiStr"], "xiushuiToFirstDuration": "—" if n else m["xiushuiToFirstStr"],
                "returnDaduDuration": m["returnDaduStr"], "unloadingDuration": m["unloadingStr"],
                "totalDuration": m["totalDurationStr"], "mileage": to_int_str(round(m["mileage"], 1)),
                "freight": to_int_str(m["freight"]), "overload": bool(m["isOverload"]), "_id": r["id"],
            })
        df = pd.DataFrame(rows)
        cc = {k: st.column_config.TextColumn(headers[k]) for k in SUMMARY_COLS}
        cc["distributor"] = st.column_config.SelectboxColumn(headers["distributor"], options=dist_opts)
        cc["overload"] = st.column_config.CheckboxColumn("爆量")
        cc["_id"] = None
        disabled = ["routeNo", "vehicleType", "loadRate", "workDuration", "totalDuration", "_id"] if is_admin() else True
        ver = ss().get("sum_ver", 0)
        edited = st.data_editor(df, key=f"sum_{wh}_{date_str}_{ver}", hide_index=True, width="stretch",
                                column_config=cc, disabled=disabled,
                                column_order=SUMMARY_COLS + ["overload"])
        if any(m["mileageSource"] == "estimate" for m in ms):
            st.caption("📍 里程「估算」＝尚未取得實際道路里程；系統會在背景向道路導航查詢並記住結果。" )
        with st.expander("路線里程明細"):
            for r, m in zip(routes, ms):
                st.write(f"路線 {r['routeNo']}：{m['mileageRouteDesc']}")
        # 當日總計
        cap = sum(m["capacity"] for m in ms); act = sum(m["actualBoxes"] for m in ms)
        wm = sum(m["workDurationMin"] for m in ms); tm = sum(m["totalDurationMin"] for m in ms)
        mil = round(sum(m["mileage"] for m in ms) * 10) / 10; fr = sum(m["freight"] for m in ms)
        t = st.columns(7)
        for col, (lab, val) in zip(t, [("車型箱數", to_int_str(cap)), ("實際箱數", to_int_str(act)),
                                       ("裝載率", f"{L.to_fixed(act / cap * 100, 1)}%" if cap > 0 else "0.0%"),
                                       ("作業工時", L.fmt_minutes(wm)), ("合計工時", L.fmt_minutes(tm)),
                                       ("里程(km)", L.fmt_num(mil)), ("運費(元)", f"{int(fr):,}")]):
            col.metric("當日總計・" + lab, val)
        if is_admin() and st.button("💾 儲存修改", key=f"sumsave_{wh}", type="primary"):
            apply_summary_edits(date_str, wh, df, edited, routes)
    if is_admin():
        st.divider()
        c1, c2, c3 = st.columns([1, 1, 2])
        if c1.button("＋ 新增常溫車路線", width="stretch"):
            add_route(date_str, wh, L.NORMAL)
        if c2.button("＋ 新增GDP溫控車路線", width="stretch"):
            add_route(date_str, wh, L.GDP)
        with c3:
            if routes:
                pick = st.selectbox("刪除路線", [r["id"] for r in routes], index=None, placeholder="選擇要刪除的路線",
                                    format_func=lambda x: next(f"路線 {r['routeNo']}・{r['vehicleType']}" for r in routes if r["id"] == x), key=f"delpick_{wh}")
                if pick:
                    two_tap(f"delroute_{pick}", "🗑 刪除這條路線", lambda p=pick: delete_route(date_str, wh, p))
    with st.expander("工時公式說明"):
        st.markdown("- 常溫車合計工時 ＝ 作業工時 ＋ 疊貨工時 ＋ 至第一店時間 ＋ 返回大肚倉 ＋ 下貨工時\n"
                    "- GDP車合計工時 ＝ 作業工時 ＋ 疊貨工時 ＋ 至秀水時間 ＋ 秀水至第一店時間 ＋ 返回大肚倉 ＋ 下貨工時\n"
                    "- 作業工時 ＝ 末店時間 − 首店時間；裝載率 ＝ 實際箱數 ÷ 車型箱數\n"
                    "- 運費：依各倉設定運費帶入，爆量（實際箱數 > 車型箱數）自動加計一趟（正光 2500 元）")


def apply_summary_edits(date_str, wh, df0, df1, routes):
    changes = {}
    for i in range(len(df0)):
        rid = df0.loc[i, "_id"]
        row = {}
        for k in SUMMARY_COLS + ["overload"]:
            a, b = df0.loc[i, k], df1.loc[i, k]
            if str(a) != str(b) and b != "—" and a != "—":
                row[k] = b
        if row:
            changes[rid] = row
    if not changes:
        toast("沒有修改", "ℹ️")
        return

    def fn(routes_):
        out = []
        for r in routes_:
            ch = changes.get(r["id"])
            if not ch:
                out.append(r)
                continue
            r = copy.deepcopy(r)
            ov = r.setdefault("manualOverrides", L.blank_overrides())
            clean = lambda v: "" if (v is None or (isinstance(v, float) and pd.isna(v))) else str(v).strip()
            tnorm = lambda v: L.normalize_time(clean(v))
            for k, v in ch.items():
                if k == "distributor":
                    r["distributor"] = clean(v)
                elif k == "capacity":
                    r["customCapacity"] = clean(v)
                elif k in ("actualBoxes", "mileage", "freight"):
                    ov[k] = clean(v)
                elif k in ("firstStoreTime", "lastStoreTime", "toFirstStoreDuration", "toXiushuiDuration",
                           "xiushuiToFirstDuration", "returnDaduDuration"):
                    ov[k] = tnorm(v)
                elif k == "stackingDuration":
                    r["stackingDuration"] = tnorm(v)
                elif k == "unloadingDuration":
                    r["unloadingDuration"] = tnorm(v)
                elif k == "overload":
                    ov["manualOverload"] = bool(v)
            out.append(r)
        return out
    mutate_routes(date_str, wh, fn)
    ss()["sum_ver"] = ss().get("sum_ver", 0) + 1
    toast("已儲存並同步雲端")
    st.rerun()


def new_route_obj(date_str, wh, vtype, count):
    cfg = cfgs[wh]
    nxt = count + 1
    return L.make_route(f"route_{int(time.time() * 1000)}_{uuid.uuid4().hex[:4]}", nxt, vtype, 0, cfg,
                        L.scheduled_stores(date_str, vtype, cfg, f"new_{nxt}"), isManualAdd=True)


def add_route(date_str, wh, vtype):
    mutate_routes(date_str, wh, lambda routes: routes + [new_route_obj(date_str, wh, vtype, len(routes))])
    toast(f"已新增{vtype}路線")
    st.rerun()


def delete_route(date_str, wh, rid):
    mutate_routes(date_str, wh, lambda routes: [dict(r, routeNo=str(i + 1)) for i, r in enumerate([x for x in routes if x["id"] != rid])])
    toast("已刪除該路線", "ℹ️")


# ====================================================================== 手輸專區
def render_manual(date_str):
    wh = st.radio("倉別", L.WAREHOUSES, index=L.WAREHOUSES.index("正光"), horizontal=True, key="man_wh")
    routes = get_routes(date_str, wh)
    st.markdown(f"**{L.slash(date_str)}（{L.weekday_label(date_str)}）　{wh}　手輸專區（配送時間及箱數）**")
    if not routes:
        st.info("當日預設不出車（尚無手輸配送單），如臨時出車請按下方「新增」")
    for r in routes:
        m = L.compute_metrics(r, cfgs[wh], wh)
        chip = "chip-n" if m["isNormal"] else "chip-g"
        with st.expander(f"{route_title(r, m)}　｜　{route_summary_line(m)}", expanded=True):
            top = st.columns([1, 1, 1, 2])
            vt = top[0].selectbox("專車型", [L.NORMAL, L.GDP], index=0 if m["isNormal"] else 1, key=f"vt_{r['id']}_{r['vehicleType']}")
            dist_opts = sorted(set(cfgs[wh].get("distributors", [])) | set(L.BASE_DISTRIBUTORS) | ({r['distributor']} if r.get('distributor') else set()))
            dist = top[1].selectbox("配送商", dist_opts, index=dist_opts.index(r["distributor"]) if r.get("distributor") in dist_opts else 0, key=f"dist_{r['id']}_{r.get('distributor')}")
            rd = top[2].text_input("進貨日（空白＝與配送日相同）", value=r.get("receiveDate") or "", key=f"rd_{r['id']}_{r.get('receiveDate') or ''}", placeholder="YYYY-MM-DD")
            if (vt != r["vehicleType"]) or (dist != r.get("distributor")) or (rd.strip() != (r.get("receiveDate") or "")):
                if top[3].button("套用專車型／配送商／進貨日", key=f"apply_{r['id']}"):
                    def fn(x, vt=vt, dist=dist, rd=rd.strip()):
                        x = dict(x)
                        if vt != x["vehicleType"]:
                            has_box = any(L.num(s.get(k)) > 0 for s in x.get("stores", []) for k in ("boxes", "exposedBoxes", "transferBoxes", "otherBoxes", "recycleBoxes"))
                            x.update(vehicleType=vt, vehicleIndex=0, customCapacity="")
                            if not has_box:
                                x["stores"] = L.scheduled_stores(date_str, vt, cfgs[wh], x["id"])
                        x["distributor"] = dist
                        x["receiveDate"] = rd
                        return x
                    mutate_route(date_str, wh, r["id"], fn)
                    toast("已套用")
                    st.rerun()
            route_entry_form(date_str, wh, r, m, "man", admin_extras=True)
            rules = [x for x in cfgs[wh].get("scheduleRules", []) if L.parse_store_list(x.get("storesText"))]
            if rules:
                c1, c2 = st.columns([3, 1])
                pick = c1.selectbox("套用排程店名", range(len(rules)), index=None, placeholder="選擇排程",
                                    format_func=lambda i: rules[i].get("label") or rules[i]["vehicleType"], key=f"rule_{r['id']}")
                if pick is not None and c2.button("套用", key=f"ruleb_{r['id']}"):
                    rule = rules[pick]
                    names = L.parse_store_list(rule["storesText"])
                    mutate_route(date_str, wh, r["id"], lambda x, rule=rule, names=names: dict(
                        x, vehicleType=rule["vehicleType"],
                        stores=[L.new_store(f"st_{int(time.time() * 1000)}_{i}", n) for i, n in enumerate(names)]))
                    toast(f"已套用「{rule.get('label') or rule['vehicleType']}」排程店名")
                    st.rerun()
            two_tap(f"mdel_{r['id']}", "🗑 刪除此路線", lambda rid=r["id"]: delete_route(date_str, wh, rid))
    c1, c2 = st.columns(2)
    if c1.button("＋ 新增常溫車手輸單", width="stretch"):
        add_route(date_str, wh, L.NORMAL)
    if c2.button("＋ 新增GDP溫控車手輸單", width="stretch"):
        add_route(date_str, wh, L.GDP)


# ====================================================================== 查詢區
def query_df(rows):
    cols = ["配送日", "進貨日", "倉別", "路線", "車型", "車牌", "運務士", "配送商", "車型箱數", "實際箱數", "裝載率",
            "首店時間", "末店時間", "作業工時", "合計工時", "運費(元)"]
    data = [[r["periodLabel"], r["receiveLabel"], r["warehouse"], r["routeNo"], r["vehicleType"], r["plate"], r["driver"],
             r["distributor"], r["capacity"], r["actualBoxes"], r["loadRateStr"], r["firstStoreTime"], r["lastStoreTime"],
             r["workDurationStr"], r["totalDurationStr"], r["freight"]] for r in rows]
    return pd.DataFrame(data, columns=cols)


def query_xlsx(rows, crit):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    df = query_df(rows)
    wb = Workbook(); ws = wb.active; ws.title = "查詢報表"
    ws.append([f"醫藥配送彙整查詢報表（日別：{crit['granularity']}｜區間：{L.slash(crit['startDate'])} ~ {L.slash(crit['endDate'])}）"])
    ws.append(list(df.columns))
    for c in ws[2]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1E293B"); c.alignment = Alignment(horizontal="center")
    for r in df.itertuples(index=False):
        ws.append(list(r))
    tc = sum(r["capacity"] for r in rows); ta = sum(r["actualBoxes"] for r in rows)
    ws.append([f"查詢總計（共 {len(rows)} 筆）"] + [""] * 7 + [tc, ta, f"{L.to_fixed(ta / tc * 100, 1)}%" if tc > 0 else "0.0%", "-", "-",
              L.fmt_minutes(sum(r["workDurationMin"] for r in rows)), L.fmt_minutes(sum(r["totalDurationMin"] for r in rows)),
              sum(r["freight"] for r in rows)])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 14
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()


def render_query(date_str):
    st.markdown("### 查詢條件")
    c = st.columns(6)
    start = c[0].date_input("起始日期", value=pd.Timestamp(L.add_days(TODAY, -30)).date(), key="q_start")
    end = c[1].date_input("結束日期", value=pd.Timestamp(TODAY).date(), key="q_end")
    gran = c[2].selectbox("日別", ["日", "月"], key="q_gran")
    vtype = c[3].selectbox("項目", ["全選", L.GDP, L.NORMAL], key="q_vt")
    whs = c[4].selectbox("倉別", ["全選"] + L.WAREHOUSES, key="q_wh")
    all_d = sorted(set(L.BASE_DISTRIBUTORS) | {d for w in L.WAREHOUSES for d in cfgs[w].get("distributors", [])})
    dist = c[5].selectbox("配送商", ["全選"] + all_d, key="q_dist")
    crit = {"startDate": str(start), "endDate": str(end), "granularity": gran, "vehicleType": vtype, "warehouse": whs, "distributor": dist}
    saved = store.list_days(crit["startDate"], crit["endDate"])
    rows = L.build_query_rows(saved, cfgs, crit, date_str, TODAY, session)
    st.markdown(f"**查詢結果：共 {len(rows)} 筆**")
    df = query_df(rows)
    st.dataframe(df, width="stretch", hide_index=True)
    if rows:
        tc = sum(r["capacity"] for r in rows); ta = sum(r["actualBoxes"] for r in rows)
        t = st.columns(5)
        t[0].metric("車型箱數合計", to_int_str(tc)); t[1].metric("實際箱數合計", to_int_str(ta))
        t[2].metric("平均裝載率", f"{L.to_fixed(ta / tc * 100, 1)}%" if tc > 0 else "0.0%")
        t[3].metric("合計工時", L.fmt_minutes(sum(r["totalDurationMin"] for r in rows)))
        t[4].metric("運費合計(元)", f"{int(sum(r['freight'] for r in rows)):,}")
        st.download_button("⬇ 下載 EXCEL", query_xlsx(rows, crit), file_name=f"醫藥配送查詢_{crit['startDate']}_{crit['endDate']}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    render_media_query(crit)


def render_media_query(crit):
    st.markdown("### 照片與簽名查詢")
    photos = store.list_media("photos", crit["startDate"], crit["endDate"])
    sigs = store.list_media("signatures", crit["startDate"], crit["endDate"])
    wh_f = lambda x: crit["warehouse"] == "全選" or x["warehouse"] == crit["warehouse"]
    vt_f = lambda x: crit["vehicleType"] == "全選" or x["vehicleType"] == crit["vehicleType"]
    photos = [p for p in photos if wh_f(p) and vt_f(p)]
    sigs = [s for s in sigs if wh_f(s) and vt_f(s)]
    names = sorted({x.get("storeName") for x in photos + sigs if x.get("storeName")})
    f1, f2 = st.columns(2)
    store_f = f1.selectbox("門市", ["全部門市"] + names, key="mq_store")
    type_f = f2.selectbox("車型", ["全部車型", L.NORMAL, L.GDP], key="mq_type")
    keep = lambda x: (store_f == "全部門市" or x.get("storeName") == store_f) and (type_f == "全部車型" or x["vehicleType"] == type_f)
    photos = sorted([p for p in photos if keep(p)], key=lambda p: (p["dateStr"], p["createdAt"]))
    sigs = sorted([s for s in sigs if keep(s)], key=lambda s: (s["dateStr"], s["signedAt"]))
    st.caption(f"照片 {len(photos)} 張・簽名 {len(sigs)} 份")

    def zip_bytes(items, namer):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for i, it in enumerate(items):
                z.writestr(namer(it, i), M.data_url_to_bytes(it["dataUrl"]))
        return buf.getvalue()

    d1, d2 = st.columns(2)
    if photos:
        d1.download_button("⬇ 下載全部照片（ZIP）", zip_bytes(photos, lambda p, i: M.photo_file_name(p, i)), file_name="配送照片.zip", mime="application/zip")
    if sigs:
        d2.download_button("⬇ 下載全部簽名（ZIP）", zip_bytes(sigs, lambda s, i: M.signature_file_name(s)), file_name="門市簽名.zip", mime="application/zip")
    if photos:
        st.markdown("**照片**")
        cols = st.columns(4)
        for i, p in enumerate(photos[:80]):
            with cols[i % 4]:
                badge = "GDP" if p["vehicleType"] == L.GDP else "常溫"
                st.image(M.data_url_to_bytes(p["dataUrl"]), width="stretch")
                st.markdown(f"**{p.get('storeName') or '（未指定門市）'}** `{badge}`  \n{L.slash(p['dateStr'])} {M.clock(p['createdAt'])}・{p['warehouse']}・路線{p['routeNo']}")
                st.download_button("下載", M.data_url_to_bytes(p["dataUrl"]), file_name=M.photo_file_name(p), mime="image/jpeg", key=f"dlp_{p['id']}")
        if len(photos) > 80:
            st.caption("僅顯示前 80 張，其餘請用「下載全部照片」。")
    if sigs:
        st.markdown("**簽名**")
        cols = st.columns(4)
        for i, s in enumerate(sigs[:80]):
            with cols[i % 4]:
                badge = "GDP" if s["vehicleType"] == L.GDP else "常溫"
                st.image(M.data_url_to_bytes(s["dataUrl"]), width="stretch")
                st.markdown(f"**{s.get('storeName') or '（門市）'}** `{badge}`  \n{L.slash(s['dateStr'])} {M.clock(s['signedAt'])}・{s['warehouse']}・{s['vehicleType']}・路線{s['routeNo']}"
                            + (f"・{s['signerName']}" if s.get("signerName") else ""))
                st.download_button("下載", M.data_url_to_bytes(s["dataUrl"]), file_name=M.signature_file_name(s), mime="image/png", key=f"dls_{s['id']}")


# ====================================================================== 設定（車輛與排程、表格標題）
def vehicle_rows(vs):
    return pd.DataFrame([{"id": v["id"], "plate": v["plate"], "driver": v["driver"], "tonnage": v["tonnage"],
                          "capacity": v["capacity"], "freight": v["freight"],
                          "startDate": pd.Timestamp(v["startDate"]).date() if v.get("startDate") else None} for v in vs],
                        columns=["id", "plate", "driver", "tonnage", "capacity", "freight", "startDate"])


def rows_to_vehicles(df):
    out = []
    for _, r in df.iterrows():
        sd = r["startDate"]
        out.append({"id": r["id"] if isinstance(r["id"], str) and r["id"] else f"v_{int(time.time() * 1000)}_{uuid.uuid4().hex[:4]}",
                    "plate": "" if pd.isna(r["plate"]) else str(r["plate"]).strip(),
                    "driver": "" if pd.isna(r["driver"]) else str(r["driver"]).strip(),
                    "tonnage": "" if pd.isna(r["tonnage"]) else str(r["tonnage"]).strip(),
                    "capacity": "" if pd.isna(r["capacity"]) else str(r["capacity"]).strip(),
                    "freight": "" if pd.isna(r["freight"]) else str(r["freight"]).strip(),
                    "startDate": "" if (sd is None or pd.isna(sd)) else str(sd)})
    return out


VCOLS = {"id": None,
         "plate": st.column_config.TextColumn("車牌"), "driver": st.column_config.TextColumn("運務士姓名"),
         "tonnage": st.column_config.TextColumn("噸位"), "capacity": st.column_config.TextColumn("總裝載數（箱）"),
         "freight": st.column_config.TextColumn("運費（元/台）"),
         "startDate": st.column_config.DateColumn("開始日期", help="空白＝一直有效；新增專車從此日期開始計算")}


def render_settings(date_str):
    st.markdown("### 車輛參數與配送排程設定（多人雲端同步）")
    wh = st.radio("設定倉別", L.WAREHOUSES, index=L.WAREHOUSES.index("正光"), horizontal=True, key="set_wh")
    cfg = cfgs[wh]
    ver = ss().get("set_ver", 0)
    with st.form(f"setform_{wh}_{ver}"):
        st.markdown("**常溫車設定**（可在表格最下方空白列新增專車；開始日期可空白）")
        nv = st.data_editor(vehicle_rows(cfg["normalVehicles"]), key=f"nv_{wh}_{ver}", num_rows="dynamic", hide_index=True,
                            column_config=VCOLS, width="stretch")
        st.markdown("**GDP溫控車設定**")
        gv = st.data_editor(vehicle_rows(cfg["gdpVehicles"]), key=f"gv_{wh}_{ver}", num_rows="dynamic", hide_index=True,
                            column_config=VCOLS, width="stretch")
        st.markdown("**配送排程店名**（用「、」分隔店名）")
        rules = []
        for i, r in enumerate(cfg["scheduleRules"]):
            rc = st.columns([2, 1, 2, 4])
            label = rc[0].text_input("說明", value=r["label"], key=f"rl_{wh}_{ver}_{i}")
            vt = rc[1].selectbox("車型", [L.NORMAL, L.GDP], index=0 if r["vehicleType"] == L.NORMAL else 1, key=f"rv_{wh}_{ver}_{i}")
            days = rc[2].multiselect("星期", [1, 2, 3, 4, 5, 6, 0], default=r["days"], format_func=lambda d: L.WEEKDAY_LABELS[d], key=f"rd_{wh}_{ver}_{i}")
            txt = rc[3].text_input("店名", value=r["storesText"], key=f"rs_{wh}_{ver}_{i}")
            rules.append({"id": r["id"], "label": label, "vehicleType": vt, "days": days, "storesText": txt})
        dist = st.text_input("配送商（用「、」分隔）", value="、".join(cfg["distributors"]), key=f"ds_{wh}_{ver}")
        c1, c2 = st.columns(2)
        stack = c1.text_input("預設疊貨工時", value=cfg["defaultStacking"], key=f"sk_{wh}_{ver}", placeholder="00:30")
        unl = c2.text_input("預設下貨工時", value=cfg["defaultUnloading"], key=f"ul_{wh}_{ver}", placeholder="00:30")
        coords = st.text_area("門市座標（每行：店名=緯度,經度；用於精準里程）", value=cfg["storeCoords"], key=f"co_{wh}_{ver}", height=100)
        go = st.form_submit_button("💾 儲存並雲端同步", type="primary", width="stretch")
    if go:
        new_cfg = copy.deepcopy(cfgs)
        new_cfg[wh] = {"normalVehicles": rows_to_vehicles(nv), "gdpVehicles": rows_to_vehicles(gv), "scheduleRules": rules,
                       "distributors": L.parse_store_list(dist), "defaultStacking": L.normalize_time(stack) if stack.strip() else "",
                       "defaultUnloading": L.normalize_time(unl) if unl.strip() else "", "storeCoords": coords}
        # 偵測新增專車（先前未填寫、或全新的列）
        items = []
        for key, label in (("normalVehicles", L.NORMAL), ("gdpVehicles", L.GDP)):
            for v in new_cfg[wh][key]:
                if not L.is_vehicle_configured(v):
                    continue
                old = next((o for o in cfgs[wh][key] if o["id"] == v["id"]), None)
                if old and L.is_vehicle_configured(old):
                    continue
                items.append({"wh": wh, "key": key, "label": label, "id": v["id"], "plate": v["plate"], "driver": v["driver"],
                              "startDate": v["startDate"] or date_str})
        if items:
            ss().pending_cfg = {"cfg": new_cfg, "items": items}
            st.rerun()
        else:
            save_configs(new_cfg, [], date_str)
    pend = ss().get("pending_cfg")
    if pend:
        st.markdown("<div class='sec'>📅 新增專車：請選擇開始日期</div>", unsafe_allow_html=True)
        st.info("新增的專車將從所選日期開始出車並計算，該日期之前的資料不受影響。")
        dates = {}
        for it in pend["items"]:
            dates[it["id"]] = st.date_input(f"{it['wh']}・{it['label']}・{it['plate'] or '（未填車牌）'}"
                                            f"{'（' + it['driver'] + '）' if it['driver'] else ''}　開始日期",
                                            value=pd.Timestamp(it["startDate"]).date(), key=f"nvd_{it['id']}")
        b1, b2 = st.columns(2)
        if b1.button("確認並儲存", type="primary", key="nv_confirm", width="stretch"):
            for it in pend["items"]:
                it["startDate"] = str(dates[it["id"]])
                for v in pend["cfg"][it["wh"]][it["key"]]:
                    if v["id"] == it["id"]:
                        v["startDate"] = it["startDate"]
            ss().pending_cfg = None
            save_configs(pend["cfg"], pend["items"], date_str)
        if b2.button("取消", key="nv_cancel", width="stretch"):
            ss().pending_cfg = None
            st.rerun()
    st.divider()
    st.markdown("### 配送彙整表 18 個欄位標題")
    with st.form("hdrform"):
        cols = st.columns(3)
        new_h = {}
        for i, k in enumerate(L.SUMMARY_HEADER_KEYS):
            new_h[k] = cols[i % 3].text_input(L.DEFAULT_SUMMARY_HEADERS[k], value=headers[k], key=f"hd_{k}")
        if st.form_submit_button("💾 儲存標題", type="primary"):
            store.save_config(cfgs, {k: (v or "").strip() or L.DEFAULT_SUMMARY_HEADERS[k] for k, v in new_h.items()}, by=session["label"])
            toast("表格標題已更新並雲端同步")
            st.rerun()


def save_configs(new_cfg, items, date_str):
    new_cfg = L.normalize_all_configs(new_cfg)
    store.save_config(new_cfg, headers, by=session["label"])
    dn = L.weekday_num(date_str)
    for wh in L.WAREHOUSES:
        ncfg = new_cfg[wh]

        def fn(existing, wh=wh, ncfg=ncfg):
            merged = []
            for vtype, vehicles in ((L.NORMAL, ncfg["normalVehicles"]), (L.GDP, ncfg["gdpVehicles"])):
                scheduled = dn != 0 if vtype == L.NORMAL else (dn != 0 and dn != 6)
                any_conf = any(L.is_vehicle_configured(v) for v in vehicles)
                active_idx = [i for i, v in enumerate(vehicles) if L.is_vehicle_configured(v) and L.is_vehicle_active_on(v, date_str)]
                same = [r for r in existing if r["vehicleType"] == vtype]
                target = max(len(active_idx), len(same) if same else (0 if any_conf else 1)) if scheduled else len(same)
                dist = ncfg["distributors"][0] if ncfg["distributors"] else "創新"
                for i in range(target):
                    vi = active_idx[i] if i < len(active_idx) else i
                    if i < len(same):
                        old = same[i]
                        entered = any(str(s.get("arriveTime") or "").strip() or any(L.num(s.get(k)) > 0 for k in ("boxes", "exposedBoxes", "transferBoxes", "otherBoxes", "recycleBoxes")) for s in old.get("stores", []))
                        merged.append({**old, "vehicleIndex": vi, "distributor": old.get("distributor") or dist,
                                       "stackingDuration": ncfg["defaultStacking"] or old.get("stackingDuration") or "00:30",
                                       "unloadingDuration": ncfg["defaultUnloading"] or old.get("unloadingDuration") or "00:30",
                                       "stores": old["stores"] if entered else L.scheduled_stores(date_str, vtype, ncfg, old["id"])})
                    else:
                        merged.append(L.make_route(f"route_{vtype}_{date_str}_{wh}_{i}_{int(time.time() * 1000)}", 1, vtype, vi, ncfg,
                                                   L.scheduled_stores(date_str, vtype, ncfg, f"{date_str}_{wh}_{i}")))
            return [dict(r, routeNo=str(i + 1)) for i, r in enumerate(merged)]
        store.mutate_day(date_str, wh, new_cfg[wh], fn, by=session["label"])
    # 新增專車：已存檔且日期 >= 開始日期的日子補上該車路線（其他日期不受影響）
    for it in items:
        lst = new_cfg[it["wh"]][it["key"]]
        vidx = next((i for i, v in enumerate(lst) if v["id"] == it["id"]), None)
        if vidx is None:
            continue
        for (d, w), saved in store.list_days(it["startDate"], None).items():
            if w != it["wh"] or d == date_str:
                continue
            if any(r["vehicleType"] == it["label"] and (r["vehicleIndex"] if isinstance(r.get("vehicleIndex"), int) else 0) == vidx for r in saved):
                continue

            def add(routes, d=d, w=w, it=it, vidx=vidx):
                tpl = next((r for r in L.default_routes(d, w, new_cfg[w]) if r["vehicleType"] == it["label"] and r["vehicleIndex"] == vidx), None)
                if not tpl:
                    return routes
                return routes + [dict(tpl, id=f"route_{it['label']}_{d}_{w}_v{vidx}_{int(time.time() * 1000)}", routeNo=str(len(routes) + 1))]
            store.mutate_day(d, w, new_cfg[w], add, by=session["label"])
    ss()["set_ver"] = ss().get("set_ver", 0) + 1
    toast("已儲存設定並自動帶入大樹、佑全、正光三分頁！")
    st.rerun()


# ====================================================================== 版面
def main():
    h1, h2, h3 = st.columns([4, 3, 2])
    h1.markdown("## 🚚 日翊大肚倉醫藥配送")
    cloud = store.kind == "cloud"
    h2.markdown(f"<span class='chip {'chip-ok' if cloud else 'chip-warn'}'>{'☁ 雲端同步中' if cloud else '⚠ 本機模式（未設定雲端）'}</span>"
                f"<span class='chip chip-n'>{session['label']}</span>", unsafe_allow_html=True)
    with h3:
        b1, b2 = st.columns(2)
        if b1.button("🔄 更新", width="stretch"):
            st.rerun()
        if b2.button("登出", width="stretch"):
            ss().session = None
            ss().pop("nav", None)
            st.query_params.clear()
            st.rerun()

    if "date" not in ss():
        ss().date = pd.Timestamp(TODAY).date()
    d1, d2 = st.columns([2, 3])
    ss().date = d1.date_input("配送日（＝進貨日）", value=ss().date, key="date_input")
    date_str = str(ss().date)
    d2.markdown(f"<div class='big' style='padding-top:30px'>{L.slash(date_str)}（{L.weekday_label(date_str)}）</div>", unsafe_allow_html=True)
    if d2.button("實際今日", key="today_btn"):
        ss().date = pd.Timestamp(TODAY).date()
        st.rerun()

    if is_admin():
        tabs = ["運務士專區", "配送彙整表", "手輸專區", "查詢區", "⚙ 設定"]
        if "nav" not in ss():
            ss().nav = "配送彙整表"
        nav = st.radio("功能", tabs, horizontal=True, key="nav", label_visibility="collapsed")
    else:
        nav = "運務士專區"  # 運務士只顯示運務士專區

    if nav == "運務士專區":
        render_driver(date_str)
    elif nav == "配送彙整表":
        render_summary(date_str)
    elif nav == "手輸專區":
        render_manual(date_str)
    elif nav == "查詢區":
        render_query(date_str)
    elif nav == "⚙ 設定":
        render_settings(date_str)


main()
