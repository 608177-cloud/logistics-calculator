// 醫藥配送彙整表 - 多人即時雲端同步系統
import React, { useState, useEffect, useMemo, useRef, useCallback } from 'react';
import {
  Truck,
  Snowflake,
  Cloud,
  Users,
  Copy,
  Check,
  Settings,
  Calendar,
  ChevronLeft,
  ChevronRight,
  Edit3,
  Plus,
  Trash2,
  Search,
  Download,
  FileSpreadsheet,
  Clock,
  Package,
  ArrowRight,
  RotateCcw,
  X,
  AlertCircle,
  CheckCircle2,
  DollarSign,
  LogIn,
  LogOut,
  Eye,
  EyeOff,
  Lock,
  Camera,
  ImagePlus,
  ClipboardList,
  PenLine,
  Eraser
} from 'lucide-react';
import { initializeApp, getApps, getApp } from 'firebase/app';
import {
  getAuth,
  signInAnonymously,
  signInWithCustomToken,
  onAuthStateChanged
} from 'firebase/auth';
import {
  getFirestore,
  doc,
  setDoc,
  onSnapshot,
  collection,
  deleteField,
  deleteDoc,
  query,
  where,
  orderBy,
  limit,
  getDocs
} from 'firebase/firestore';

// ==========================================
// 常數與預設資料定義
// ==========================================

const WAREHOUSES = ['大樹', '佑全', '正光'];
const BASE_DISTRIBUTORS = ['創新', '峻富', '華碩'];
const WEEKDAY_LABELS = [
  { day: 1, short: '一' },
  { day: 2, short: '二' },
  { day: 3, short: '三' },
  { day: 4, short: '四' },
  { day: 5, short: '五' },
  { day: 6, short: '六' },
  { day: 0, short: '日' }
];

const BROADCAST_CHANNEL_NAME = 'pharma_delivery_realtime_sync_v4';

// ==========================================
// 雲端設定（非 Gemini 環境請在此貼上自己的 Firebase 設定）
// ==========================================
// 1) Gemini 預覽環境：自動讀取 __firebase_config / __app_id / __initial_auth_token。
// 2) 自行部署：把 Firebase Console → 專案設定 → 您的應用程式 的 firebaseConfig 貼到下方。
//    例：{ apiKey: '...', authDomain: '...', projectId: '...', storageBucket: '...', messagingSenderId: '...', appId: '...' }
// 3) 兩者皆無：自動進入「本機模式」，資料只存在本瀏覽器 localStorage，不會多人同步。
const MANUAL_FIREBASE_CONFIG = null;
const MANUAL_APP_ID = 'pharma-delivery-app';

function resolveFirebaseConfig() {
  try {
    // eslint-disable-next-line no-undef
    if (typeof __firebase_config !== 'undefined' && __firebase_config) {
      // eslint-disable-next-line no-undef
      return typeof __firebase_config === 'string' ? JSON.parse(__firebase_config) : __firebase_config;
    }
  } catch (_) {}
  if (MANUAL_FIREBASE_CONFIG && MANUAL_FIREBASE_CONFIG.apiKey) return MANUAL_FIREBASE_CONFIG;
  return null;
}

function resolveAppId() {
  // eslint-disable-next-line no-undef
  if (typeof __app_id !== 'undefined' && __app_id) return __app_id;
  return MANUAL_APP_ID;
}

function resolveInitialAuthToken() {
  // eslint-disable-next-line no-undef
  if (typeof __initial_auth_token !== 'undefined' && __initial_auth_token) return __initial_auth_token;
  return null;
}

const LS_STATE_KEY = 'pharma_delivery_local_state_v1';
const LS_ROUTE_KM_KEY = 'pharma_route_km_cache_v1';
const LS_LAST_IDENTITY_KEY = 'pharma_last_identity_v1';
const SS_LOGIN_KEY = 'pharma_login_session_v1';
const DAILY_WRITE_DEBOUNCE_MS = 700;

function lsGet(key) {
  try {
    return typeof localStorage !== 'undefined' ? localStorage.getItem(key) : null;
  } catch (_) {
    return null;
  }
}
function lsSet(key, val) {
  try {
    if (typeof localStorage !== 'undefined') localStorage.setItem(key, val);
  } catch (_) {}
}
function ssGet(key) {
  try {
    return typeof sessionStorage !== 'undefined' ? sessionStorage.getItem(key) : null;
  } catch (_) {
    return null;
  }
}
function ssSet(key, val) {
  try {
    if (typeof sessionStorage !== 'undefined') sessionStorage.setItem(key, val);
  } catch (_) {}
}
function ssRemove(key) {
  try {
    if (typeof sessionStorage !== 'undefined') sessionStorage.removeItem(key);
  } catch (_) {}
}

// ==========================================
// 登入身份與密碼權限
// ==========================================
// 日翊：888（管理者，可操作所有功能）
// 各倉：常溫第 1~9 台 = 基準碼 + 0~8；GDP 第 1~9 台 = 基準碼 + 0~8
//   正光 111~119 / 211~219；大樹 311~319 / 411~419；佑全 511~519 / 611~619
// 倉別登入者只能看到並填寫「自己那一台車」的路線，不能開設定、改標題、新增或刪除路線。
const LOGIN_IDENTITIES = ['日翊', '正光', '大樹', '佑全'];
const ADMIN_IDENTITY = '日翊';
const ADMIN_PASSWORD = '888';
const VEHICLE_PASSWORD_BASE = {
  '正光': { normal: 111, gdp: 211 },
  '大樹': { normal: 311, gdp: 411 },
  '佑全': { normal: 511, gdp: 611 }
};
const CN_NUM = ['一', '二', '三', '四', '五', '六', '七', '八', '九'];

/** 驗證身份與密碼，成功回傳權限物件，失敗回傳 null */
function authenticate(identity, password) {
  const pwd = String(password ?? '').trim();
  if (!identity || !pwd) return null;
  if (identity === ADMIN_IDENTITY) {
    return pwd === ADMIN_PASSWORD
      ? { role: 'admin', identity, label: '日翊（管理者）' }
      : null;
  }
  const base = VEHICLE_PASSWORD_BASE[identity];
  if (!base || !/^\d{3}$/.test(pwd)) return null;
  const n = Number(pwd);
  if (n >= base.normal && n <= base.normal + 8) {
    const idx = n - base.normal;
    return {
      role: 'driver',
      identity,
      warehouse: identity,
      vehicleType: '常溫車',
      vehicleIndex: idx,
      label: `${identity}・常溫第${CN_NUM[idx]}台`
    };
  }
  if (n >= base.gdp && n <= base.gdp + 8) {
    const idx = n - base.gdp;
    return {
      role: 'driver',
      identity,
      warehouse: identity,
      vehicleType: 'GDP溫控車',
      vehicleIndex: idx,
      label: `${identity}・GDP第${CN_NUM[idx]}台`
    };
  }
  return null;
}

function restoreSession() {
  try {
    const raw = ssGet(SS_LOGIN_KEY);
    if (!raw) return null;
    const saved = JSON.parse(raw);
    return authenticate(saved.identity, saved.password);
  } catch (_) {
    return null;
  }
}

// ==========================================
// 雲端路線資料（以「單一路線」為單位合併寫入，避免多人互相覆蓋）
// ==========================================
function sanitizeRouteKey(id) {
  return String(id).replace(/[^A-Za-z0-9_-]/g, '_');
}

function sortRoutesByOrder(routes) {
  return [...routes].sort((a, b) => {
    const oa = Number.isFinite(a.order) ? a.order : 1e9;
    const ob = Number.isFinite(b.order) ? b.order : 1e9;
    if (oa !== ob) return oa - ob;
    return String(a.id).localeCompare(String(b.id));
  });
}

/** 解析雲端日資料文件：新版 routesMap；舊版 routesJson 向下相容 */
function parseDailyDocRoutes(dData) {
  let routes = null;
  if (dData.routesMap && typeof dData.routesMap === 'object') {
    routes = Object.values(dData.routesMap).filter((r) => r && typeof r === 'object' && r.id);
  } else if (dData.routesJson) {
    try {
      const parsed = JSON.parse(dData.routesJson);
      if (Array.isArray(parsed)) {
        routes = parsed.map((r, idx) => ({
          ...r,
          order: Number.isFinite(r.order) ? r.order : idx
        }));
      }
    } catch (_) {}
  }
  return routes ? sortRoutesByOrder(routes) : null;
}

function getDailyDocId(dateStr, warehouse) {
  let slug = encodeURIComponent(warehouse);
  if (warehouse === '大樹') slug = 'dashu';
  else if (warehouse === '佑全') slug = 'youquan';
  else if (warehouse === '正光') slug = 'zhengguang';
  return `${dateStr}_${slug}`;
}

/** 正光預設車輛與排程設定 */
function createZhengguangDefaultConfig() {
  return {
    normalVehicles: [
      {
        id: 'zg_nv_1',
        plate: 'KPE-5600',
        driver: '許恆凱',
        tonnage: '3.5T',
        capacity: '120',
        freight: '2500'
      }
    ],
    gdpVehicles: [
      {
        id: 'zg_gv_1',
        plate: 'KPB-1060',
        driver: '周于軒',
        tonnage: '3.5T',
        capacity: '100',
        freight: '2500'
      }
    ],
    scheduleRules: [
      {
        id: 'zg_sr_1',
        label: '常溫車（週一、三、五）藥局店名',
        vehicleType: '常溫車',
        days: [1, 3, 5],
        storesText: '03民族、02中正、01彰南、08烏日'
      },
      {
        id: 'zg_sr_2',
        label: '常溫車（週二、四、六）藥局店名',
        vehicleType: '常溫車',
        days: [2, 4, 6],
        storesText: '05鹿港、10文武、06溪湖、07員林'
      },
      {
        id: 'zg_sr_3',
        label: 'GDP溫控車（週一～週五）藥局店名',
        vehicleType: 'GDP溫控車',
        days: [1, 2, 3, 4, 5],
        storesText: '05鹿港、10文武、06溪湖、07員林、03民族、02中正、01彰南、08烏日'
      }
    ],
    distributors: ['創新', '峻富', '華碩'],
    defaultStacking: '00:30',
    defaultUnloading: '00:30',
    storeCoords: ''
  };
}

/** 大樹、佑全預設設定（保留欄位格子但內容空白） */
function createBlankWarehouseConfig(prefix = 'wh') {
  return {
    normalVehicles: [
      {
        id: `${prefix}_nv_1`,
        plate: '',
        driver: '',
        tonnage: '',
        capacity: '',
        freight: ''
      }
    ],
    gdpVehicles: [
      {
        id: `${prefix}_gv_1`,
        plate: '',
        driver: '',
        tonnage: '',
        capacity: '',
        freight: ''
      }
    ],
    scheduleRules: [
      {
        id: `${prefix}_sr_1`,
        label: '常溫車排程店名',
        vehicleType: '常溫車',
        days: [1, 2, 3, 4, 5, 6],
        storesText: ''
      },
      {
        id: `${prefix}_sr_2`,
        label: 'GDP溫控車排程店名',
        vehicleType: 'GDP溫控車',
        days: [1, 2, 3, 4, 5],
        storesText: ''
      }
    ],
    distributors: [],
    defaultStacking: '',
    defaultUnloading: '',
    storeCoords: ''
  };
}

/** 建立三倉預設設定物件 */
function createDefaultWarehouseConfigs() {
  return {
    '大樹': createBlankWarehouseConfig('ds'),
    '佑全': createBlankWarehouseConfig('yq'),
    '正光': createZhengguangDefaultConfig()
  };
}

/** 正規化單一倉別設定（向下相容舊資料並補齊運費欄位） */
function normalizeSingleWarehouseConfig(raw, fallback) {
  if (!raw || typeof raw !== 'object') {
    return JSON.parse(JSON.stringify(fallback));
  }
  const normalizeVehicles = (list, fallbackList) => {
    if (!Array.isArray(list)) return JSON.parse(JSON.stringify(fallbackList));
    return list.map((v, idx) => {
      const fb = fallbackList[idx] || fallbackList[0] || {};
      return {
        id: v.id || `v_${idx}_${Date.now()}`,
        plate: v.plate ?? '',
        driver: v.driver ?? '',
        tonnage: v.tonnage ?? '',
        startDate: typeof v.startDate === 'string' ? v.startDate : '',
        capacity: v.capacity !== undefined && v.capacity !== null ? String(v.capacity) : '',
        freight:
          v.freight !== undefined && v.freight !== null
            ? String(v.freight)
            : fb.freight ?? ''
      };
    });
  };
  return {
    normalVehicles: normalizeVehicles(raw.normalVehicles, fallback.normalVehicles),
    gdpVehicles: normalizeVehicles(raw.gdpVehicles, fallback.gdpVehicles),
    scheduleRules: Array.isArray(raw.scheduleRules)
      ? raw.scheduleRules.map((r, idx) => ({
          id: r.id || `sr_${idx}_${Date.now()}`,
          label: r.label ?? '',
          vehicleType: r.vehicleType === 'GDP溫控車' ? 'GDP溫控車' : '常溫車',
          days: Array.isArray(r.days) ? r.days : [1, 2, 3, 4, 5],
          storesText: r.storesText ?? ''
        }))
      : JSON.parse(JSON.stringify(fallback.scheduleRules)),
    distributors: Array.isArray(raw.distributors)
      ? raw.distributors.filter(Boolean)
      : JSON.parse(JSON.stringify(fallback.distributors)),
    defaultStacking:
      raw.defaultStacking !== undefined ? String(raw.defaultStacking) : fallback.defaultStacking,
    defaultUnloading:
      raw.defaultUnloading !== undefined ? String(raw.defaultUnloading) : fallback.defaultUnloading,
    storeCoords:
      typeof raw.storeCoords === 'string' ? raw.storeCoords : fallback.storeCoords ?? ''
  };
}

/** 正規化三倉完整設定 */
function normalizeAllWarehouseConfigs(rawConfigs) {
  const defaults = createDefaultWarehouseConfigs();
  if (!rawConfigs || typeof rawConfigs !== 'object') return defaults;
  return {
    '大樹': normalizeSingleWarehouseConfig(rawConfigs['大樹'], defaults['大樹']),
    '佑全': normalizeSingleWarehouseConfig(rawConfigs['佑全'], defaults['佑全']),
    '正光': normalizeSingleWarehouseConfig(rawConfigs['正光'], defaults['正光'])
  };
}

// 「配送彙整表」18個可手動修改欄位標題（含里程與運費欄）
const DEFAULT_SUMMARY_HEADERS = {
  routeNo: '路線',
  vehicleType: '車型',
  distributor: '配送商',
  capacity: '車型箱數',
  actualBoxes: '實際箱數',
  loadRate: '裝載率',
  firstStoreTime: '首店時間',
  lastStoreTime: '末店時間',
  workDuration: '作業工時',
  stackingDuration: '疊貨工時',
  toFirstStoreDuration: '至第一店時間',
  toXiushuiDuration: '至秀水時間',
  xiushuiToFirstDuration: '秀水至第一店時間',
  returnDaduDuration: '返回大肚倉',
  unloadingDuration: '下貨工時',
  totalDuration: '合計工時',
  mileage: '里程',
  freight: '運費'
};

const SUMMARY_HEADER_KEYS = [
  'routeNo',
  'vehicleType',
  'distributor',
  'capacity',
  'actualBoxes',
  'loadRate',
  'firstStoreTime',
  'lastStoreTime',
  'workDuration',
  'stackingDuration',
  'toFirstStoreDuration',
  'toXiushuiDuration',
  'xiushuiToFirstDuration',
  'returnDaduDuration',
  'unloadingDuration',
  'totalDuration',
  'mileage',
  'freight'
];

const STORE_INPUT_COLS = [
  'name',
  'arriveTime',
  'boxes',
  'exposedBoxes',
  'transferBoxes',
  'otherBoxes',
  'recycleBoxes'
];

// ==========================================
// 日期、時間與排程輔助函式
// ==========================================

/** 取得本地今日 YYYY-MM-DD */
function getTodayDateStr() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

/** 將 YYYY-MM-DD 轉為 YYYY/MM/DD 顯示 */
function formatSlashDate(dateStr) {
  if (!dateStr) return '';
  return dateStr.replace(/-/g, '/');
}

/** 取得日期對應星期資訊 */
function getWeekdayInfo(dateStr) {
  if (!dateStr) return { dayNum: 1, label: '週一' };
  const [y, m, d] = dateStr.split('-').map(Number);
  const dt = new Date(y, (m || 1) - 1, d || 1);
  const dayNum = dt.getDay();
  const map = ['週日', '週一', '週二', '週三', '週四', '週五', '週六'];
  return { dayNum, label: map[dayNum] || '' };
}

/** 日期加減天數 */
function addDaysToDateStr(dateStr, deltaDays) {
  const [y, m, d] = dateStr.split('-').map(Number);
  const dt = new Date(y, m - 1, d);
  dt.setDate(dt.getDate() + deltaDays);
  const ny = dt.getFullYear();
  const nm = String(dt.getMonth() + 1).padStart(2, '0');
  const nd = String(dt.getDate()).padStart(2, '0');
  return `${ny}-${nm}-${nd}`;
}

/** 快速 4 碼時間格式化，例如 0830 -> 08:30、905 -> 09:05 */
function normalizeTimeInput(raw) {
  if (raw === null || raw === undefined) return '';
  const trimmed = String(raw).trim();
  if (!trimmed) return '';

  // 純數字輸入自動轉為 HH:MM
  if (/^\d{3,4}$/.test(trimmed)) {
    const padded = trimmed.padStart(4, '0');
    const hh = Math.min(23, parseInt(padded.slice(0, 2), 10));
    const mm = Math.min(59, parseInt(padded.slice(2, 4), 10));
    return `${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`;
  }

  // H:MM 或 HH:M
  const match = trimmed.match(/^(\d{1,2}):(\d{1,2})$/);
  if (match) {
    const hh = Math.min(23, parseInt(match[1], 10));
    const mm = Math.min(59, parseInt(match[2], 10));
    return `${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`;
  }

  return trimmed;
}

/** 將 HH:MM 解析為總分鐘數，無效則回傳 null */
function parseHHMMToMinutes(str) {
  if (!str || typeof str !== 'string') return null;
  const normalized = normalizeTimeInput(str);
  const match = normalized.match(/^(\d{1,2}):(\d{2})$/);
  if (!match) return null;
  const hh = parseInt(match[1], 10);
  const mm = parseInt(match[2], 10);
  if (Number.isNaN(hh) || Number.isNaN(mm) || mm < 0 || mm > 59) return null;
  return hh * 60 + mm;
}

/** 將總分鐘數格式化為 HH:MM */
function formatMinutesToHHMM(totalMinutes) {
  if (totalMinutes === null || totalMinutes === undefined || Number.isNaN(totalMinutes)) {
    return '00:00';
  }
  const safe = Math.max(0, Math.round(totalMinutes));
  const hh = Math.floor(safe / 60);
  const mm = safe % 60;
  return `${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`;
}

/** 計算兩時間點差距分鐘（end >= start 時回傳差值） */
function calcDiffMinutes(startStr, endStr) {
  const s = parseHHMMToMinutes(startStr);
  const e = parseHHMMToMinutes(endStr);
  if (s === null || e === null) return null;
  if (e >= s) return e - s;
  return null;
}

/** 將排程字串分割為藥局陣列 */
function parseStoreListText(text) {
  if (!text || typeof text !== 'string') return [];
  return text
    .split(/[、,，\n;；]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

/** 車輛在指定日期是否已生效（開始日期空白＝一直有效） */
function isVehicleActiveOnDate(v, dateStr) {
  if (!v || !v.startDate) return true;
  return String(v.startDate) <= String(dateStr);
}

/** 判斷車輛設定列是否已填寫有效資料 */
function isVehicleConfigured(v) {
  if (!v) return false;
  return Boolean(
    (v.plate && String(v.plate).trim()) ||
      (v.driver && String(v.driver).trim()) ||
      (v.tonnage && String(v.tonnage).trim()) ||
      (v.capacity && String(v.capacity).trim()) ||
      (v.freight && String(v.freight).trim())
  );
}

/** 根據日期、倉別與車型取得預設藥局門市明細列 */
function getScheduledStoresForRoute(dateStr, warehouse, vehicleType, whConfig, idPrefix = '') {
  const cfg = whConfig || createBlankWarehouseConfig();
  const { dayNum } = getWeekdayInfo(dateStr);
  const rules = Array.isArray(cfg.scheduleRules) ? cfg.scheduleRules : [];

  // 篩選符合車型與星期的排程規則
  const matchedRules = rules.filter(
    (r) =>
      r.vehicleType === vehicleType &&
      Array.isArray(r.days) &&
      r.days.includes(dayNum) &&
      parseStoreListText(r.storesText).length > 0
  );

  // 若當日無特定星期匹配（例如週日預覽），退回同車型第一筆有效規則
  const fallbackRules =
    matchedRules.length > 0
      ? matchedRules
      : rules.filter(
          (r) => r.vehicleType === vehicleType && parseStoreListText(r.storesText).length > 0
        ).slice(0, 1);

  const storeNames = [];
  fallbackRules.forEach((r) => {
    parseStoreListText(r.storesText).forEach((name) => {
      if (!storeNames.includes(name)) storeNames.push(name);
    });
  });

  if (storeNames.length === 0) {
    // 若該倉尚未設定店名（如空白的大樹/佑全），預設提供 4 列空白輸入列方便直接 key-in
    return Array.from({ length: 4 }, (_, idx) => ({
      id: `st_${idPrefix || Date.now()}_${idx}`,
      name: '',
      arriveTime: '',
      boxes: '',
      exposedBoxes: '',
      transferBoxes: '',
      otherBoxes: '',
      recycleBoxes: ''
    }));
  }

  return storeNames.map((name, idx) => ({
    id: `st_${idPrefix || Date.now()}_${idx}`,
    name,
    arriveTime: '',
    boxes: '',
    exposedBoxes: '',
    transferBoxes: '',
    otherBoxes: '',
      recycleBoxes: ''
  }));
}

/** 判斷路線是否已有使用者輸入之資料 */
function hasRouteUserActivity(route) {
  if (!route) return false;
  const isNonEmpty = (v) => v !== '' && v !== undefined && v !== null;
  if (isNonEmpty(route.customCapacity)) return true;
  if (
    route.departTime ||
    route.arriveXiushui ||
    route.departXiushui ||
    route.arriveFirstStore ||
    route.returnDaduTime
  ) {
    return true;
  }
  const ov = route.manualOverrides || {};
  if (
    isNonEmpty(ov.actualBoxes) ||
    isNonEmpty(ov.firstStoreTime) ||
    isNonEmpty(ov.lastStoreTime) ||
    isNonEmpty(ov.toFirstStoreDuration) ||
    isNonEmpty(ov.toXiushuiDuration) ||
    isNonEmpty(ov.xiushuiToFirstDuration) ||
    isNonEmpty(ov.returnDaduDuration) ||
    isNonEmpty(ov.mileage) ||
    isNonEmpty(ov.freight) ||
    Boolean(ov.manualOverload)
  ) {
    return true;
  }
  return (route.stores || []).some(
    (st) =>
      (st.arriveTime && String(st.arriveTime).trim() !== '') ||
      (isNonEmpty(st.boxes) && Number(st.boxes) > 0) ||
      (isNonEmpty(st.exposedBoxes) && Number(st.exposedBoxes) > 0) ||
      (isNonEmpty(st.transferBoxes) && Number(st.transferBoxes) > 0) ||
      (isNonEmpty(st.otherBoxes) && Number(st.otherBoxes) > 0 || Number(st.recycleBoxes) > 0)
  );
}

/** 根據某倉設定建立當日預設路線陣列（週六GDP不出車、週日二台皆不出車） */
function createDefaultRoutesForDateWarehouse(dateStr, warehouse, whConfig) {
  const { dayNum } = getWeekdayInfo(dateStr);
  // 週日：常溫車與 GDP 溫控車預設皆不出車，不產生列表
  if (dayNum === 0) {
    return [];
  }

  const cfg = whConfig || createBlankWarehouseConfig();
  const defaultDistributor =
    Array.isArray(cfg.distributors) && cfg.distributors.length > 0
      ? cfg.distributors[0]
      : '創新';
  const stackingDefault = cfg.defaultStacking || '00:30';
  const unloadingDefault = cfg.defaultUnloading || '00:30';

  // 依車輛「開始日期」決定當日有哪些車出車；保留車輛在設定清單中的原始序號
  const pickActive = (list) => {
    const all = list || [];
    const configured = all.map((v, i) => ({ v, i })).filter(({ v }) => isVehicleConfigured(v));
    if (configured.length === 0) return [{ v: all[0] || {}, i: 0 }];
    return configured.filter(({ v }) => isVehicleActiveOnDate(v, dateStr));
  };
  // 週六 GDP 溫控車預設不出車，不產生列表
  const normalList = pickActive(cfg.normalVehicles);
  const gdpList = dayNum === 6 ? [] : pickActive(cfg.gdpVehicles);

  const routes = [];
  let seq = 1;

  normalList.forEach(({ i: idx }) => {
    routes.push({
      id: `route_norm_${dateStr}_${warehouse}_${seq}`,
      order: seq - 1,
      routeNo: String(seq),
      vehicleType: '常溫車',
      vehicleIndex: idx,
      distributor: defaultDistributor,
      customCapacity: '',
      departTime: '',
      arriveXiushui: '',
      departXiushui: '',
      arriveFirstStore: '',
      returnDaduTime: '',
      stackingDuration: stackingDefault,
      unloadingDuration: unloadingDefault,
      manualOverrides: {
        actualBoxes: '',
        firstStoreTime: '',
        lastStoreTime: '',
        toFirstStoreDuration: '',
        toXiushuiDuration: '',
        xiushuiToFirstDuration: '',
        returnDaduDuration: '',
        mileage: '',
        freight: '',
        manualOverload: false
      },
      stores: getScheduledStoresForRoute(
        dateStr,
        warehouse,
        '常溫車',
        cfg,
        `${dateStr}_${warehouse}_${seq}`
      )
    });
    seq += 1;
  });

  gdpList.forEach(({ i: idx }) => {
    routes.push({
      id: `route_gdp_${dateStr}_${warehouse}_${seq}`,
      order: seq - 1,
      routeNo: String(seq),
      vehicleType: 'GDP溫控車',
      vehicleIndex: idx,
      distributor: defaultDistributor,
      customCapacity: '',
      departTime: '',
      arriveXiushui: '',
      departXiushui: '',
      arriveFirstStore: '',
      returnDaduTime: '',
      stackingDuration: stackingDefault,
      unloadingDuration: unloadingDefault,
      manualOverrides: {
        actualBoxes: '',
        firstStoreTime: '',
        lastStoreTime: '',
        toFirstStoreDuration: '',
        toXiushuiDuration: '',
        xiushuiToFirstDuration: '',
        returnDaduDuration: '',
        mileage: '',
        freight: '',
        manualOverload: false
      },
      stores: getScheduledStoresForRoute(
        dateStr,
        warehouse,
        'GDP溫控車',
        cfg,
        `${dateStr}_${warehouse}_${seq}`
      )
    });
    seq += 1;
  });

  return routes;
}

// ==========================================
// 出車至返廠（大肚倉）路線里程計算資料與輔助函式
// ==========================================

const LOCATION_NODES = {
  DADU: { label: '大肚倉', lat: 24.1502, lng: 120.5435, keywords: ['大肚倉', '大肚'] },
  XIUSHUI: { label: '正光秀水', lat: 24.0615, lng: 120.4945, keywords: ['正光秀水', '秀水'] },
  S01: { label: '01彰南', lat: 24.0853, lng: 120.5621, keywords: ['01彰南', '彰南'] },
  S02: { label: '02中正', lat: 24.0835, lng: 120.5432, keywords: ['02中正', '中正'] },
  S03: { label: '03民族', lat: 24.0754, lng: 120.5413, keywords: ['03民族', '民族'] },
  S05: { label: '05鹿港', lat: 24.0598, lng: 120.4368, keywords: ['05鹿港', '鹿港'] },
  S06: { label: '06溪湖', lat: 23.9602, lng: 120.4789, keywords: ['06溪湖', '溪湖'] },
  S07: { label: '07員林', lat: 23.9615, lng: 120.5819, keywords: ['07員林', '員林'] },
  S08: { label: '08烏日', lat: 24.1079, lng: 120.6248, keywords: ['08烏日', '烏日'] },
  S10: { label: '10文武', lat: 24.0499, lng: 120.4391, keywords: ['10文武', '文武'] },
  GAOGONG: { label: '高工', lat: 24.1145, lng: 120.6632, keywords: ['高工'] },
  HEMEI: { label: '和美', lat: 24.1112, lng: 120.4961, keywords: ['和美'] },
  SHENGANG: { label: '伸港', lat: 24.1469, lng: 120.4855, keywords: ['伸港'] },
  HUATAN: { label: '花壇', lat: 24.0251, lng: 120.5382, keywords: ['花壇'] },
  DACUN: { label: '大村', lat: 23.9936, lng: 120.5665, keywords: ['大村'] },
  PUXIN: { label: '埔心', lat: 23.9531, lng: 120.5418, keywords: ['埔心'] },
  YONGJING: { label: '永靖', lat: 23.9248, lng: 120.5474, keywords: ['永靖'] },
  SHETOU: { label: '社頭', lat: 23.8975, lng: 120.5885, keywords: ['社頭'] },
  TIANZHONG: { label: '田中', lat: 23.8588, lng: 120.5866, keywords: ['田中'] },
  BEIDOU: { label: '北斗', lat: 23.8715, lng: 120.5256, keywords: ['北斗'] },
  ERLIN: { label: '二林', lat: 23.9001, lng: 120.3698, keywords: ['二林'] },
  SHALU: { label: '沙鹿', lat: 24.2335, lng: 120.5661, keywords: ['沙鹿'] },
  LONGJING: { label: '龍井', lat: 24.1932, lng: 120.5458, keywords: ['龍井'] },
  WUQI: { label: '梧棲', lat: 24.2549, lng: 120.5315, keywords: ['梧棲'] },
  QINGSHUI: { label: '清水', lat: 24.2685, lng: 120.5748, keywords: ['清水'] },
  DALI: { label: '大里', lat: 24.0994, lng: 120.6778, keywords: ['大里'] },
  TAIPING: { label: '太平', lat: 24.1265, lng: 120.7154, keywords: ['太平'] },
  WUFENG: { label: '霧峰', lat: 24.0618, lng: 120.7002, keywords: ['霧峰'] },
  NANTUN: { label: '南屯', lat: 24.1388, lng: 120.6401, keywords: ['南屯'] },
  XITUN: { label: '西屯', lat: 24.1652, lng: 120.6358, keywords: ['西屯'] },
  BEITUN: { label: '北屯', lat: 24.1821, lng: 120.6865, keywords: ['北屯'] },
  FENGYUAN: { label: '豐原', lat: 24.2518, lng: 120.7185, keywords: ['豐原'] }
};

// ==== 實際道路里程 ====
// 以「路線座標串」向 OSRM 道路導航服務查詢實際行車公里數（driving），結果快取於 localStorage。
// 尚未查到（或離線）時，暫以直線距離 × 1.32 估算並標示「估算」。
// 大肚倉、各門市的座標：內建門市為鄉鎮級近似座標；若要精準，請在「車輛與排程設定」的
// 「門市座標」欄位輸入各藥局實際座標（格式：店名=緯度,經度），該店即以實際座標計算。
const ROUTE_KM_CACHE = new Map();
const ROUTE_KM_FAILED_AT = new Map();
const ROUTE_KM_INFLIGHT = new Set();
const ROUTE_KM_RETRY_MS = 5 * 60 * 1000;

(function loadRouteKmCache() {
  try {
    const raw = lsGet(LS_ROUTE_KM_KEY);
    if (!raw) return;
    Object.entries(JSON.parse(raw)).forEach(([k, v]) => {
      if (typeof v === 'number' && Number.isFinite(v)) ROUTE_KM_CACHE.set(k, v);
    });
  } catch (_) {}
})();

function persistRouteKmCache() {
  try {
    lsSet(LS_ROUTE_KM_KEY, JSON.stringify(Object.fromEntries(ROUTE_KM_CACHE)));
  } catch (_) {}
}

/** 解析「店名=緯度,經度」多行文字 */
function parseStoreCoordsText(text) {
  const map = {};
  if (!text || typeof text !== 'string') return map;
  text.split(/[\n;；]+/).forEach((line) => {
    const m = line
      .trim()
      .match(/^(.+?)\s*[=＝:：]\s*(-?\d+(?:\.\d+)?)\s*[,，\s]\s*(-?\d+(?:\.\d+)?)$/);
    if (!m) return;
    const lat = parseFloat(m[2]);
    const lng = parseFloat(m[3]);
    if (Number.isFinite(lat) && Number.isFinite(lng) && Math.abs(lat) <= 90 && Math.abs(lng) <= 180) {
      map[m[1].trim()] = { lat, lng };
    }
  });
  return map;
}

/** 依店名找出地點節點：先找設定內的實際座標，再找內建門市資料 */
function resolveStopNode(storeName, whConfig) {
  if (!storeName || typeof storeName !== 'string') return null;
  const trimmed = storeName.trim();
  if (!trimmed) return null;

  const custom = parseStoreCoordsText(whConfig?.storeCoords);
  if (custom[trimmed]) {
    return { key: `C:${trimmed}`, label: trimmed, ...custom[trimmed] };
  }
  for (const [name, pos] of Object.entries(custom)) {
    if (name.length >= 2 && (trimmed.includes(name) || name.includes(trimmed))) {
      return { key: `C:${name}`, label: name, ...pos };
    }
  }

  for (const [key, node] of Object.entries(LOCATION_NODES)) {
    if (key === 'DADU' || key === 'XIUSHUI') continue;
    if ((node.keywords || []).some((kw) => trimmed.includes(kw))) {
      return { key, label: node.label, lat: node.lat, lng: node.lng };
    }
  }
  return null;
}

function haversineKm(a, b) {
  const toRad = (deg) => (deg * Math.PI) / 180;
  const dLat = toRad(b.lat - a.lat);
  const dLng = toRad(b.lng - a.lng);
  const sinLat = Math.sin(dLat / 2);
  const sinLng = Math.sin(dLng / 2);
  const h = sinLat * sinLat + Math.cos(toRad(a.lat)) * Math.cos(toRad(b.lat)) * sinLng * sinLng;
  return 2 * 6371 * Math.asin(Math.min(1, Math.sqrt(h)));
}

function estimateChainKm(nodes) {
  let sum = 0;
  for (let i = 0; i < nodes.length - 1; i += 1) sum += haversineKm(nodes[i], nodes[i + 1]);
  return Math.round(sum * 1.32 * 10) / 10;
}

function chainKeyOf(nodes) {
  return nodes.map((n) => `${n.lat.toFixed(5)},${n.lng.toFixed(5)}`).join('|');
}

/** 向 OSRM 查詢整條路線實際道路里程；回傳 'ok' | 'fail' | 'skip' */
async function fetchRoadKmForChain(chainKey, nodes) {
  if (!chainKey || ROUTE_KM_CACHE.has(chainKey) || ROUTE_KM_INFLIGHT.has(chainKey)) return 'skip';
  const failedAt = ROUTE_KM_FAILED_AT.get(chainKey);
  if (failedAt && Date.now() - failedAt < ROUTE_KM_RETRY_MS) return 'skip';

  ROUTE_KM_INFLIGHT.add(chainKey);
  const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
  const timer = setTimeout(() => ctrl && ctrl.abort(), 12000);
  try {
    const coords = nodes.map((n) => `${n.lng},${n.lat}`).join(';');
    const res = await fetch(
      `https://router.project-osrm.org/route/v1/driving/${coords}?overview=false`,
      ctrl ? { signal: ctrl.signal } : undefined
    );
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    const meters = data?.routes?.[0]?.distance;
    if (data?.code !== 'Ok' || typeof meters !== 'number') throw new Error('no route');
    ROUTE_KM_CACHE.set(chainKey, meters / 1000);
    ROUTE_KM_FAILED_AT.delete(chainKey);
    persistRouteKmCache();
    return 'ok';
  } catch (err) {
    ROUTE_KM_FAILED_AT.set(chainKey, Date.now());
    return 'fail';
  } finally {
    clearTimeout(timer);
    ROUTE_KM_INFLIGHT.delete(chainKey);
  }
}

/** 計算單一路線由大肚倉出車至返廠之總里程公里數 */
function calculateRoundTripMileage(route, warehouseName = '', whConfig = null) {
  const none = (desc) => ({ km: 0, routeDesc: desc, source: 'none', chainKey: '', nodes: [] });
  if (!route) return none('尚無路線資料');
  const isNormal = route.vehicleType === '常溫車';
  const ov = route.manualOverrides || {};

  const dadu = { key: 'DADU', label: LOCATION_NODES.DADU.label, lat: LOCATION_NODES.DADU.lat, lng: LOCATION_NODES.DADU.lng };
  const xiushui = {
    key: 'XIUSHUI',
    label: LOCATION_NODES.XIUSHUI.label,
    lat: LOCATION_NODES.XIUSHUI.lat,
    lng: LOCATION_NODES.XIUSHUI.lng
  };

  const passesXiushui =
    !isNormal &&
    (warehouseName === '正光' ||
      Boolean(route.arriveXiushui) ||
      Boolean(route.departXiushui) ||
      Boolean(ov.toXiushuiDuration));

  const matched = [];
  (Array.isArray(route.stores) ? route.stores : []).forEach((st) => {
    const node = resolveStopNode(st.name, whConfig);
    if (node && matched[matched.length - 1]?.key !== node.key) matched.push(node);
  });

  let chain;
  if (matched.length === 0) {
    if (passesXiushui && (Boolean(route.arriveXiushui) || Boolean(route.departXiushui))) {
      chain = [dadu, xiushui, dadu];
    } else {
      return none('尚無可辨識門市路線，可直接手動輸入里程');
    }
  } else {
    chain = [dadu, ...(passesXiushui ? [xiushui] : []), ...matched, dadu];
  }

  const chainKey = chainKeyOf(chain);
  const labels = chain.map((n) => n.label).join(' → ');
  if (ROUTE_KM_CACHE.has(chainKey)) {
    const km = Math.round(ROUTE_KM_CACHE.get(chainKey) * 10) / 10;
    return {
      km,
      routeDesc: `${labels}（實際道路 ${km} km）`,
      source: 'road',
      chainKey,
      nodes: chain
    };
  }
  const km = estimateChainKm(chain);
  return {
    km,
    routeDesc: `${labels}（估算 ${km} km，尚未取得實際道路里程）`,
    source: 'estimate',
    chainKey,
    nodes: chain
  };
}

// ==========================================
// 路線指標與工時、裝載率、里程、運費核心計算函式
// ==========================================

function computeRouteMetrics(route, whConfig, warehouseName = '') {
  const cfg = whConfig || createBlankWarehouseConfig();
  const isNormal = route.vehicleType === '常溫車';
  const vehicleList = isNormal ? cfg.normalVehicles || [] : cfg.gdpVehicles || [];
  const vIdx = typeof route.vehicleIndex === 'number' ? route.vehicleIndex : 0;
  const vehicleMeta =
    vehicleList[vIdx] ||
    vehicleList[0] || {
      plate: '',
      driver: '',
      tonnage: '',
      capacity: '',
      freight: ''
    };

  const ov = route.manualOverrides || {};

  // 1. 車型箱數（優先使用路線手動修改值，否則帶入設定總裝載數）
  const defaultCap =
    vehicleMeta.capacity !== '' && vehicleMeta.capacity !== undefined
      ? Number(vehicleMeta.capacity) || 0
      : warehouseName === '正光'
      ? isNormal
        ? 120
        : 100
      : 0;
  const capacity =
    route.customCapacity !== '' && route.customCapacity !== undefined
      ? Number(route.customCapacity) || 0
      : defaultCap;

  // 2. 各門市箱數加總與到店時間收集
  const rawStores = Array.isArray(route.stores) ? route.stores : [];
  let sumBoxes = 0;
  let sumExposed = 0;
  let sumTransfer = 0;
  let sumOther = 0;
  let sumRecycle = 0; // 回收：僅顯示，不計入合計箱數／實際箱數
  const validStoreTimes = [];

  const computedStores = rawStores.map((st) => {
    const b1 = Number(st.boxes) || 0;
    const b2 = Number(st.exposedBoxes) || 0;
    const b3 = Number(st.transferBoxes) || 0;
    const b4 = Number(st.otherBoxes) || 0;
    const rowTotal = b1 + b2 + b3 + b4;
    sumBoxes += b1;
    sumExposed += b2;
    sumTransfer += b3;
    sumOther += b4;
    sumRecycle += Number(st.recycleBoxes) || 0;

    const mins = parseHHMMToMinutes(st.arriveTime);
    if (mins !== null) {
      validStoreTimes.push({ mins, str: normalizeTimeInput(st.arriveTime) });
    }

    return {
      ...st,
      rowTotal
    };
  });

  const storesTotalBoxes = sumBoxes + sumExposed + sumTransfer + sumOther;

  // 3. 實際箱數（支援彙整表覆寫或自動由手輸門市合計帶入）
  const actualBoxes =
    ov.actualBoxes !== '' && ov.actualBoxes !== undefined
      ? Number(ov.actualBoxes) || 0
      : storesTotalBoxes;

  // 4. 裝載率 = 實際箱數 / 車型箱數
  const loadRateNum = capacity > 0 ? (actualBoxes / capacity) * 100 : 0;
  const loadRateStr = `${loadRateNum.toFixed(1)}%`;

  // 5. 首店時間 & 末店時間
  validStoreTimes.sort((a, b) => a.mins - b.mins);
  const autoFirstStoreTime = validStoreTimes.length > 0 ? validStoreTimes[0].str : '';
  const autoLastStoreTime =
    validStoreTimes.length > 0 ? validStoreTimes[validStoreTimes.length - 1].str : '';

  const firstStoreTime =
    ov.firstStoreTime !== '' && ov.firstStoreTime !== undefined
      ? ov.firstStoreTime
      : autoFirstStoreTime || (isNormal ? route.arriveFirstStore || '' : route.arriveFirstStore || '');
  const lastStoreTime =
    ov.lastStoreTime !== '' && ov.lastStoreTime !== undefined
      ? ov.lastStoreTime
      : autoLastStoreTime;

  // 6. 作業工時 = 末店時間 - 首店時間
  const workDiff = calcDiffMinutes(firstStoreTime, lastStoreTime);
  const workDurationMin = workDiff !== null ? workDiff : 0;
  const workDurationStr = formatMinutesToHHMM(workDurationMin);

  // 7. 疊貨工時（預設 00:30）
  const stackingStr =
    route.stackingDuration !== '' && route.stackingDuration !== undefined
      ? route.stackingDuration
      : cfg.defaultStacking || '00:30';
  const stackingMin = parseHHMMToMinutes(stackingStr) ?? 30;

  // 8. 至第一店時間 / 至秀水時間 / 秀水至第一店時間
  let autoToFirstMin = 0;
  if (route.departTime && route.arriveFirstStore) {
    const d = calcDiffMinutes(route.departTime, route.arriveFirstStore);
    autoToFirstMin = d !== null ? d : parseHHMMToMinutes(route.arriveFirstStore) ?? 0;
  } else if (route.departTime && firstStoreTime) {
    const d = calcDiffMinutes(route.departTime, firstStoreTime);
    autoToFirstMin = d !== null ? d : 0;
  } else if (route.arriveFirstStore) {
    autoToFirstMin = parseHHMMToMinutes(route.arriveFirstStore) ?? 0;
  }

  const toFirstStoreStr =
    ov.toFirstStoreDuration !== '' && ov.toFirstStoreDuration !== undefined
      ? ov.toFirstStoreDuration
      : formatMinutesToHHMM(autoToFirstMin);
  const toFirstStoreMin = parseHHMMToMinutes(toFirstStoreStr) ?? 0;

  let autoToXiushuiMin = 0;
  if (route.departTime && route.arriveXiushui) {
    const d = calcDiffMinutes(route.departTime, route.arriveXiushui);
    autoToXiushuiMin = d !== null ? d : parseHHMMToMinutes(route.arriveXiushui) ?? 0;
  } else if (route.arriveXiushui) {
    autoToXiushuiMin = parseHHMMToMinutes(route.arriveXiushui) ?? 0;
  }
  const toXiushuiStr =
    ov.toXiushuiDuration !== '' && ov.toXiushuiDuration !== undefined
      ? ov.toXiushuiDuration
      : formatMinutesToHHMM(autoToXiushuiMin);
  const toXiushuiMin = parseHHMMToMinutes(toXiushuiStr) ?? 0;

  let autoXiushuiToFirstMin = 0;
  const targetFirstClock = route.arriveFirstStore || firstStoreTime;
  if (route.departXiushui && targetFirstClock) {
    const d = calcDiffMinutes(route.departXiushui, targetFirstClock);
    autoXiushuiToFirstMin = d !== null ? d : 0;
  } else if (route.arriveXiushui && targetFirstClock) {
    const d = calcDiffMinutes(route.arriveXiushui, targetFirstClock);
    autoXiushuiToFirstMin = d !== null ? d : 0;
  }
  const xiushuiToFirstStr =
    ov.xiushuiToFirstDuration !== '' && ov.xiushuiToFirstDuration !== undefined
      ? ov.xiushuiToFirstDuration
      : formatMinutesToHHMM(autoXiushuiToFirstMin);
  const xiushuiToFirstMin = parseHHMMToMinutes(xiushuiToFirstStr) ?? 0;

  // 9. 返回大肚倉時間
  let autoReturnDaduMin = 0;
  if (route.returnDaduTime) {
    if (lastStoreTime) {
      const d = calcDiffMinutes(lastStoreTime, route.returnDaduTime);
      autoReturnDaduMin = d !== null ? d : parseHHMMToMinutes(route.returnDaduTime) ?? 0;
    } else {
      autoReturnDaduMin = parseHHMMToMinutes(route.returnDaduTime) ?? 0;
    }
  }
  const returnDaduStr =
    ov.returnDaduDuration !== '' && ov.returnDaduDuration !== undefined
      ? ov.returnDaduDuration
      : formatMinutesToHHMM(autoReturnDaduMin);
  const returnDaduMin = parseHHMMToMinutes(returnDaduStr) ?? 0;

  // 10. 下貨工時（預設 00:30）
  const unloadingStr =
    route.unloadingDuration !== '' && route.unloadingDuration !== undefined
      ? route.unloadingDuration
      : cfg.defaultUnloading || '00:30';
  const unloadingMin = parseHHMMToMinutes(unloadingStr) ?? 30;

  // 11. 合計工時公式：
  // 常溫車：作業工時 + 疊貨工時 + 至第一店時間 + 返回大肚倉時間 + 下貨工時
  // GDP車：作業工時 + 疊貨工時 + 至正光秀水時間 + 秀水至第一店時間 + 返回大肚倉 + 下貨工時
  const totalDurationMin = isNormal
    ? workDurationMin + stackingMin + toFirstStoreMin + returnDaduMin + unloadingMin
    : workDurationMin +
      stackingMin +
      toXiushuiMin +
      xiushuiToFirstMin +
      returnDaduMin +
      unloadingMin;
  const totalDurationStr = formatMinutesToHHMM(totalDurationMin);

  // 12. 出車到返廠里程計算（大肚倉 -> [GDP經正光秀水] -> 依序各配送門市 -> 返回大肚倉）
  const {
    km: autoMileage,
    routeDesc: mileageRouteDesc,
    source: mileageSource,
    chainKey: mileageChainKey,
    nodes: mileageNodes
  } = calculateRoundTripMileage(route, warehouseName, cfg);
  const mileage =
    ov.mileage !== '' && ov.mileage !== null && ov.mileage !== undefined
      ? Number(ov.mileage) || 0
      : autoMileage;

  // 13. 運費計算：
  // 依各倉設定運費自動帶入（正光預設二車型皆 2500 元/台），如有爆量則自動再加 2500 元（或其他倉設定之單台運費）
  const configuredFreight =
    vehicleMeta.freight !== '' &&
    vehicleMeta.freight !== null &&
    vehicleMeta.freight !== undefined
      ? Number(vehicleMeta.freight) || 0
      : warehouseName === '正光'
      ? 2500
      : 0;
  const baseFreight = configuredFreight;
  const isAutoOverload = capacity > 0 && actualBoxes > capacity;
  const isOverload = isAutoOverload || Boolean(ov.manualOverload);
  const overloadExtra =
    warehouseName === '正光' ? 2500 : baseFreight > 0 ? baseFreight : 2500;
  const autoFreight = baseFreight + (isOverload ? overloadExtra : 0);
  const freight =
    ov.freight !== '' && ov.freight !== null && ov.freight !== undefined
      ? Number(ov.freight) || 0
      : autoFreight;

  return {
    isNormal,
    vehicleMeta,
    capacity,
    computedStores,
    sumBoxes,
    sumExposed,
    sumTransfer,
    sumOther,
    sumRecycle,
    storesTotalBoxes,
    actualBoxes,
    loadRateNum,
    loadRateStr,
    firstStoreTime,
    lastStoreTime,
    workDurationMin,
    workDurationStr,
    stackingStr,
    stackingMin,
    toFirstStoreMin,
    toFirstStoreStr,
    toXiushuiMin,
    toXiushuiStr,
    xiushuiToFirstMin,
    xiushuiToFirstStr,
    returnDaduMin,
    returnDaduStr,
    unloadingStr,
    unloadingMin,
    totalDurationMin,
    totalDurationStr,
    autoMileage,
    mileageRouteDesc,
    mileageSource,
    mileageChainKey,
    mileageNodes,
    mileage,
    baseFreight,
    isAutoOverload,
    isOverload,
    overloadExtra,
    autoFreight,
    freight
  };
}

// ==========================================
// 照片與簽名：壓縮、下載、本機儲存（本機模式用）
// ==========================================

const MEDIA_COLLECTIONS = { photos: 'pharma_photos', signatures: 'pharma_signatures' };
const MAX_PHOTO_DATAURL_CHARS = 650000; // Firestore 單一文件上限 1MiB，預留空間

/** 將照片自動縮小並壓縮為 JPEG（最長邊 1280px，必要時再降畫質／尺寸） */
async function compressImageFile(file) {
  let source = null;
  let objectUrl = null;
  let w = 0;
  let h = 0;
  if (typeof createImageBitmap === 'function') {
    try {
      source = await createImageBitmap(file, { imageOrientation: 'from-image' });
      w = source.width;
      h = source.height;
    } catch (_) {
      source = null;
    }
  }
  if (!source) {
    objectUrl = URL.createObjectURL(file);
    source = await new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error('無法讀取照片'));
      img.src = objectUrl;
    });
    w = source.naturalWidth || source.width;
    h = source.naturalHeight || source.height;
  }
  try {
    if (!w || !h) throw new Error('照片尺寸無效');
    const attempts = [
      [1280, 0.72],
      [1280, 0.6],
      [1024, 0.55],
      [800, 0.5]
    ];
    let result = null;
    for (const [side, q] of attempts) {
      const scale = Math.min(1, side / Math.max(w, h));
      const cw = Math.max(1, Math.round(w * scale));
      const ch = Math.max(1, Math.round(h * scale));
      const canvas = document.createElement('canvas');
      canvas.width = cw;
      canvas.height = ch;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#ffffff';
      ctx.fillRect(0, 0, cw, ch);
      ctx.drawImage(source, 0, 0, cw, ch);
      const dataUrl = canvas.toDataURL('image/jpeg', q);
      result = { dataUrl, width: cw, height: ch, bytes: Math.round(dataUrl.length * 0.75) };
      if (dataUrl.length <= MAX_PHOTO_DATAURL_CHARS) break;
    }
    return result;
  } finally {
    if (source && typeof source.close === 'function') source.close();
    if (objectUrl) URL.revokeObjectURL(objectUrl);
  }
}

function dataUrlToBlob(dataUrl) {
  const [head, body] = String(dataUrl).split(',');
  const mime = (head.match(/data:([^;]+)/) || [])[1] || 'application/octet-stream';
  const bin = atob(body || '');
  const arr = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) arr[i] = bin.charCodeAt(i);
  return new Blob([arr], { type: mime });
}

function safeFileName(name) {
  return String(name).replace(/[\\/:*?"<>|\s]+/g, '_');
}

function downloadDataUrl(dataUrl, fileName) {
  try {
    const url = URL.createObjectURL(dataUrlToBlob(dataUrl));
    const a = document.createElement('a');
    a.href = url;
    a.download = safeFileName(fileName);
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  } catch (_) {}
}

/** 照片下載檔名：日期_倉別_車型_路線_店名_時間 */
function photoFileName(p, idx = null) {
  return `${p.dateStr}_${p.warehouse}_${p.vehicleType}_路線${p.routeNo}_${p.storeName || '未指定門市'}_${formatClock(p.createdAt).replace(':', '')}${
    idx === null ? '' : `_${idx + 1}`
  }.jpg`;
}

function formatClock(ts) {
  if (!ts) return '';
  const d = new Date(ts);
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

/** 簽名文件 ID：同日同路線同門市固定一份（重簽即覆蓋） */
function signatureDocId(dateStr, warehouse, routeId, storeId) {
  return `sg_${encodeURIComponent(`${dateStr}|${warehouse}|${routeId}|${storeId}`)}`;
}

// 本機模式：照片與簽名存在 IndexedDB（不支援時退回記憶體）
const memoryMedia = { photos: new Map(), signatures: new Map() };
let mediaDbPromise = null;
function getMediaDb() {
  if (!mediaDbPromise) {
    mediaDbPromise = new Promise((resolve) => {
      try {
        if (typeof indexedDB === 'undefined') {
          resolve(null);
          return;
        }
        const req = indexedDB.open('pharma_media_v1', 1);
        req.onupgradeneeded = () => {
          const db = req.result;
          ['photos', 'signatures'].forEach((n) => {
            if (!db.objectStoreNames.contains(n)) db.createObjectStore(n, { keyPath: 'id' });
          });
        };
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => resolve(null);
      } catch (_) {
        resolve(null);
      }
    });
  }
  return mediaDbPromise;
}
const localMediaStore = {
  async put(kind, item) {
    memoryMedia[kind].set(item.id, item);
    const db = await getMediaDb();
    if (!db) return;
    await new Promise((resolve) => {
      const tx = db.transaction(kind, 'readwrite');
      tx.objectStore(kind).put(item);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    });
  },
  async remove(kind, id) {
    memoryMedia[kind].delete(id);
    const db = await getMediaDb();
    if (!db) return;
    await new Promise((resolve) => {
      const tx = db.transaction(kind, 'readwrite');
      tx.objectStore(kind).delete(id);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    });
  },
  async all(kind) {
    const db = await getMediaDb();
    if (!db) return Array.from(memoryMedia[kind].values());
    return new Promise((resolve) => {
      const req = db.transaction(kind).objectStore(kind).getAll();
      req.onsuccess = () => resolve(req.result || []);
      req.onerror = () => resolve(Array.from(memoryMedia[kind].values()));
    });
  }
};

// ==========================================
// 門市人員線上簽名板
// ==========================================

function SignaturePadModal({ storeName, onSave, onClose }) {
  const canvasRef = useRef(null);
  const drawingRef = useRef(false);
  const lastRef = useRef(null);
  const [hasInk, setHasInk] = useState(false);
  const [signer, setSigner] = useState('');
  const W = 640;
  const H = 260;

  const clearPad = useCallback(() => {
    const c = canvasRef.current;
    const ctx = c && c.getContext ? c.getContext('2d') : null;
    if (!ctx) return;
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = '#0f172a';
    ctx.lineWidth = 3.5;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    setHasInk(false);
  }, []);

  useEffect(() => {
    clearPad();
  }, [clearPad]);

  const getPos = (e) => {
    const c = canvasRef.current;
    const rect = c.getBoundingClientRect();
    return {
      x: ((e.clientX - rect.left) * W) / (rect.width || W),
      y: ((e.clientY - rect.top) * H) / (rect.height || H)
    };
  };

  const handleDown = (e) => {
    e.preventDefault();
    const c = canvasRef.current;
    const ctx = c.getContext('2d');
    if (!ctx) return;
    try {
      c.setPointerCapture(e.pointerId);
    } catch (_) {}
    drawingRef.current = true;
    const p = getPos(e);
    lastRef.current = p;
    ctx.beginPath();
    ctx.moveTo(p.x, p.y);
    ctx.lineTo(p.x + 0.1, p.y + 0.1);
    ctx.stroke();
    setHasInk(true);
  };
  const handleMove = (e) => {
    if (!drawingRef.current) return;
    e.preventDefault();
    const ctx = canvasRef.current.getContext('2d');
    if (!ctx) return;
    const p = getPos(e);
    ctx.beginPath();
    ctx.moveTo(lastRef.current.x, lastRef.current.y);
    ctx.lineTo(p.x, p.y);
    ctx.stroke();
    lastRef.current = p;
  };
  const handleUp = () => {
    drawingRef.current = false;
  };

  return (
    <div className="fixed inset-0 z-[60] bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-3 overflow-y-auto">
      <div className="bg-white rounded-3xl shadow-2xl w-full max-w-2xl overflow-hidden">
        <div className="px-5 py-4 bg-slate-800 text-white flex items-center justify-between">
          <div className="flex items-center gap-2 font-extrabold text-base sm:text-lg">
            <PenLine className="w-5 h-5 text-teal-300" />
            <span>門市簽名：{storeName || '（未填店名）'}</span>
          </div>
          <button type="button" onClick={onClose} className="p-1.5 rounded-lg hover:bg-slate-700">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-4 sm:p-5 space-y-4">
          <input
            type="text"
            value={signer}
            onChange={(e) => setSigner(e.target.value)}
            placeholder="簽名人姓名／職稱（選填）"
            className="w-full h-12 px-4 rounded-xl border-2 border-slate-300 text-base font-semibold focus:outline-none focus:border-teal-500"
          />
          <div className="rounded-2xl border-2 border-dashed border-slate-400 bg-white overflow-hidden">
            <canvas
              ref={canvasRef}
              width={W}
              height={H}
              onPointerDown={handleDown}
              onPointerMove={handleMove}
              onPointerUp={handleUp}
              onPointerCancel={handleUp}
              onPointerLeave={handleUp}
              style={{ touchAction: 'none', width: '100%', aspectRatio: `${W} / ${H}` }}
              className="block cursor-crosshair"
            />
          </div>
          <p className="text-xs text-slate-500 text-center">請門市人員用手指或滑鼠在上方框內簽名</p>

          <div className="grid grid-cols-3 gap-2.5">
            <button
              type="button"
              onClick={clearPad}
              className="h-14 inline-flex items-center justify-center gap-1.5 rounded-xl border-2 border-rose-200 bg-rose-50 text-rose-700 font-extrabold text-base"
            >
              <Eraser className="w-5 h-5" />
              <span>清除重簽</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              className="h-14 rounded-xl border-2 border-slate-300 bg-white text-slate-700 font-extrabold text-base"
            >
              取消
            </button>
            <button
              type="button"
              disabled={!hasInk}
              onClick={() => onSave(canvasRef.current.toDataURL('image/png'), signer.trim())}
              className="h-14 rounded-xl bg-teal-600 disabled:bg-slate-300 text-white font-extrabold text-base"
            >
              確認簽名
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

// ==========================================
// 登入入口畫面（手機單手操作：大字體、高觸控高度）
// ==========================================

function LoginScreen({ onLogin }) {
  const [identity, setIdentity] = useState(() => {
    const last = lsGet(LS_LAST_IDENTITY_KEY);
    return LOGIN_IDENTITIES.includes(last) ? last : '';
  });
  const [password, setPassword] = useState('');
  const [showPwd, setShowPwd] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!identity) {
      setError('請先選擇登入身份');
      return;
    }
    if (!password) {
      setError('請輸入登入密碼');
      return;
    }
    const session = authenticate(identity, password);
    if (!session) {
      setError('身份或密碼錯誤，請重新輸入');
      setPassword('');
      return;
    }
    setError('');
    onLogin(session, password.trim());
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-b from-teal-50 to-slate-100 px-4 py-8">
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-md bg-white rounded-3xl border border-slate-200 shadow-xl p-6 sm:p-8 space-y-5"
      >
        <div className="flex flex-col items-center gap-3 text-center">
          <div className="w-16 h-16 rounded-2xl bg-teal-600 text-white flex items-center justify-center shadow">
            <Package className="w-8 h-8" />
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 leading-snug">
            日翊大肚倉醫藥配送入口
          </h1>
        </div>

        {/* 第一排：登入身份 */}
        <select
          value={identity}
          onChange={(e) => {
            setIdentity(e.target.value);
            setError('');
          }}
          className={`w-full h-16 px-4 rounded-2xl border-2 border-slate-300 bg-white text-xl font-bold focus:outline-none focus:border-teal-500 focus:ring-4 focus:ring-teal-100 ${
            identity ? 'text-slate-900' : 'text-slate-400'
          }`}
        >
          <option value="" disabled>
            請選擇登入身份
          </option>
          {LOGIN_IDENTITIES.map((name) => (
            <option key={name} value={name} className="text-slate-900">
              {name}
            </option>
          ))}
        </select>

        {/* 第二排：密碼（手機自動喚起數字鍵盤，可顯示／隱藏） */}
        <div className="relative">
          <div className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400">
            <Lock className="w-6 h-6" />
          </div>
          <input
            type={showPwd ? 'text' : 'password'}
            inputMode="numeric"
            pattern="[0-9]*"
            maxLength={3}
            autoComplete="off"
            placeholder="請登入密碼"
            value={password}
            onChange={(e) => {
              setPassword(e.target.value.replace(/\D/g, '').slice(0, 3));
              setError('');
            }}
            className="w-full h-16 pl-14 pr-16 rounded-2xl border-2 border-slate-300 bg-white text-2xl font-mono font-bold tracking-widest placeholder:text-xl placeholder:font-sans placeholder:font-bold placeholder:tracking-normal placeholder:text-slate-400 focus:outline-none focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
          />
          <button
            type="button"
            onClick={() => setShowPwd((v) => !v)}
            aria-label={showPwd ? '隱藏密碼' : '顯示密碼'}
            className="absolute right-1 top-1/2 -translate-y-1/2 w-14 h-14 flex items-center justify-center rounded-xl text-slate-500 active:bg-slate-100"
          >
            {showPwd ? <EyeOff className="w-6 h-6" /> : <Eye className="w-6 h-6" />}
          </button>
        </div>

        {error && (
          <div className="flex items-center gap-2 px-4 py-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-base font-semibold">
            <AlertCircle className="w-5 h-5 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <button
          type="submit"
          className="w-full h-16 inline-flex items-center justify-center gap-2 rounded-2xl bg-teal-600 active:bg-teal-700 hover:bg-teal-700 text-white text-xl font-extrabold shadow-md transition"
        >
          <LogIn className="w-6 h-6" />
          <span>登入</span>
        </button>
      </form>
    </div>
  );
}

// ==========================================
// 主應用元件 App
// ==========================================

export default function App() {
  // 登入身份與權限（日翊＝管理者；其他＝只能操作自己那一台車）
  const [session, setSession] = useState(() => restoreSession());
  const isLoggedIn = Boolean(session);
  const isAdmin = session?.role === 'admin';
  const defaultWarehouse = session && session.role !== 'admin' ? session.warehouse : '正光';
  // 實際道路里程查詢完成後遞增，用來觸發重新計算
  const [mileageVersion, setMileageVersion] = useState(0);

  /** 依登入身份過濾路線（倉別登入者僅能看到自己的那一台車） */
  const filterRoutesForSession = useCallback(
    (routes) => {
      if (!session) return [];
      if (session.role === 'admin') return routes;
      return routes.filter(
        (r) =>
          r.vehicleType === session.vehicleType &&
          (Number.isInteger(r.vehicleIndex) ? r.vehicleIndex : 0) === session.vehicleIndex
      );
    },
    [session]
  );
  const allowedWarehouses = isAdmin ? WAREHOUSES : session ? [session.warehouse] : [];

  // 頂部三大分頁：「配送彙整表」、「手輸專區」、「查詢區」
  const [activeMainTab, setActiveMainTab] = useState(() => (session && session.role !== 'admin' ? 'driver' : 'summary'));

  // 小分頁：點入分頁預設顯示在「正光」
  const [summarySubTab, setSummarySubTab] = useState(() => (session && session.role !== 'admin' ? session.warehouse : '正光'));
  const [manualSubTab, setManualSubTab] = useState(() => (session && session.role !== 'admin' ? session.warehouse : '正光'));

  // 運務士專區：倉別、目前選取的路線、照片與簽名
  const [driverSubTab, setDriverSubTab] = useState(() => (session && session.role !== 'admin' ? session.warehouse : '正光'));
  const [driverRouteId, setDriverRouteId] = useState('');
  // 'pending' | 'cloud' | 'local'：照片簽名的儲存位置（與主同步一致）
  const [mediaMode, setMediaMode] = useState('pending');
  const [mediaTick, setMediaTick] = useState(0);
  const [mediaPhotos, setMediaPhotos] = useState([]);
  const [mediaSignatures, setMediaSignatures] = useState([]);
  const [uploadBusy, setUploadBusy] = useState('');
  const [viewPhoto, setViewPhoto] = useState(null);
  const [signTarget, setSignTarget] = useState(null);
  const [armedDeleteKey, setArmedDeleteKey] = useState('');
  const armTimerRef = useRef(null);
  const photoTargetRef = useRef(null); // 目前要上傳照片的對應門市
  const [mediaStoreFilter, setMediaStoreFilter] = useState('');
  const [newVehicleDialog, setNewVehicleDialog] = useState(null);
  const cameraInputRef = useRef(null);
  const galleryInputRef = useRef(null);
  const [mediaQuery, setMediaQuery] = useState({
    loading: false,
    photos: [],
    signatures: [],
    capped: false
  });

  // 配送日期（預設同步今日實際日期，配送日 = 進貨日）
  const [todayStr, setTodayStr] = useState(() => getTodayDateStr());
  const [selectedDate, setSelectedDate] = useState(() => getTodayDateStr());

  // 雲端同步核心狀態
  const [warehouseConfigs, setWarehouseConfigs] = useState(() =>
    createDefaultWarehouseConfigs()
  );
  const [summaryHeaders, setSummaryHeaders] = useState(() => ({
    ...DEFAULT_SUMMARY_HEADERS
  }));
  // dailyRecords 結構: { [dateStr]: { 大樹: Route[], 佑全: Route[], 正光: Route[] } }
  const [dailyRecords, setDailyRecords] = useState({});

  // 多人雲端連線狀態
  const [syncStatus, setSyncStatus] = useState('雲端同步中');
  const [onlineUsers, setOnlineUsers] = useState(1);
  const [connectionId, setConnectionId] = useState('');
  const [copiedId, setCopiedId] = useState(false);

  // 設定視窗狀態（分成 大樹、佑全、正光 三分頁）
  const [showSettingsModal, setShowSettingsModal] = useState(false);
  const [settingsModalTab, setSettingsModalTab] = useState('正光');
  const [draftConfigs, setDraftConfigs] = useState(() => createDefaultWarehouseConfigs());
  const [newDistributorInputs, setNewDistributorInputs] = useState({
    '大樹': '',
    '佑全': '',
    '正光': ''
  });

  // 表格標題手動修改視窗狀態
  const [showHeaderModal, setShowHeaderModal] = useState(false);
  const [draftHeaders, setDraftHeaders] = useState(() => ({
    ...DEFAULT_SUMMARY_HEADERS
  }));

  // 查詢區篩選狀態
  const [queryStartDate, setQueryStartDate] = useState(() => addDaysToDateStr(getTodayDateStr(), -7));
  const [queryEndDate, setQueryEndDate] = useState(() => getTodayDateStr());
  const [queryGranularity, setQueryGranularity] = useState('日'); // '日' | '月'
  const [queryVehicleType, setQueryVehicleType] = useState(() => (session && session.role !== 'admin' ? session.vehicleType : '全選')); // '全選' | 'GDP溫控車' | '常溫車'
  const [queryWarehouse, setQueryWarehouse] = useState(() => (session && session.role !== 'admin' ? session.warehouse : '全選')); // '全選' | '大樹' | '佑全' | '正光'
  const [queryDistributor, setQueryDistributor] = useState('全選'); // '全選' | '創新' | '峻富' | '華碩' ...
  const [appliedQuery, setAppliedQuery] = useState(null);

  // 輕量提示訊息 Toast（絕不使用 alert / confirm）
  const [toast, setToast] = useState(null);
  const toastTimerRef = useRef(null);

  // Firebase 與多人雲端即時同步參照
  const firestoreRef = useRef(null);
  const authUserRef = useRef(null);
  const appIdRef = useRef('pharma-delivery-app');
  const broadcastRef = useRef(null);
  // 每次開啟或重整網頁皆產生獨立 sessionId，確保關掉重開時必定從雲端載入最新資料
  const sessionIdRef = useRef(
    `SESS-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`
  );
  const recentLocalWriteIdsRef = useRef(new Set());
  const loadedV2DocKeysRef = useRef(new Set());
  // 已確認為「單路線合併格式」(routesMap) 的日資料文件
  const mapFormatDocKeysRef = useRef(new Set());
  const pendingConfigWriteRef = useRef(null);
  // 尚未送出雲端的編輯（docKey -> { dateStr, warehouse, ids, deleted, timer }）
  const dirtyDailyRef = useRef(new Map());
  // 'pending' 尚未初始化 | 'cloud' 雲端模式 | 'local' 本機模式
  const cloudModeRef = useRef('pending');
  const cloudReadyRef = useRef(false);
  const inFlightWritesRef = useRef(0);

  // 即時維護最新狀態參照，避免快速連續 key-in 或按 Enter 跳列時產生舊閉包覆蓋
  const latestStateRef = useRef({
    warehouseConfigs: createDefaultWarehouseConfigs(),
    summaryHeaders: { ...DEFAULT_SUMMARY_HEADERS },
    dailyRecords: {}
  });

  const beginWriteTrack = useCallback(() => {
    inFlightWritesRef.current += 1;
    setSyncStatus('雲端儲存中...');
  }, []);

  const endWriteTrack = useCallback((ok = true) => {
    inFlightWritesRef.current = Math.max(0, inFlightWritesRef.current - 1);
    if (!ok) {
      setSyncStatus('雲端同步重試中');
    } else if (inFlightWritesRef.current === 0) {
      setSyncStatus('雲端同步中');
    }
  }, []);

  const showToast = useCallback((message, type = 'success') => {
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    setToast({ message, type });
    toastTimerRef.current = setTimeout(() => {
      setToast(null);
    }, 2800);
  }, []);

  /** 本機模式：將設定與配送資料存入 localStorage */
  const persistLocalSnapshot = useCallback(() => {
    try {
      lsSet(
        LS_STATE_KEY,
        JSON.stringify({
          warehouseConfigs: latestStateRef.current.warehouseConfigs,
          summaryHeaders: latestStateRef.current.summaryHeaders,
          dailyRecords: latestStateRef.current.dailyRecords
        })
      );
    } catch (_) {}
  }, []);

  /** 推送三倉設定與自訂欄位標題至雲端 Firestore */
  const pushConfigToCloud = useCallback(
    (nextConfigs, nextHeaders) => {
      if (broadcastRef.current) {
        try {
          broadcastRef.current.postMessage({
            type: 'CONFIG_SYNC',
            senderSession: sessionIdRef.current,
            payload: {
              warehouseConfigs: nextConfigs,
              summaryHeaders: nextHeaders
            }
          });
        } catch (_) {}
      }

      if (cloudModeRef.current === 'local') {
        persistLocalSnapshot();
        return;
      }

      if (!firestoreRef.current || !authUserRef.current) {
        pendingConfigWriteRef.current = {
          warehouseConfigs: nextConfigs,
          summaryHeaders: nextHeaders
        };
        return;
      }

      const writeId = `cfg_${sessionIdRef.current}_${Date.now()}_${Math.random()
        .toString(36)
        .slice(2, 7)}`;
      recentLocalWriteIdsRef.current.add(writeId);

      const sharedDocRef = doc(
        firestoreRef.current,
        'artifacts',
        appIdRef.current,
        'public',
        'data',
        'pharma_state',
        'shared_main'
      );

      beginWriteTrack();
      setDoc(
        sharedDocRef,
        {
          warehouseConfigsJson: JSON.stringify(nextConfigs),
          summaryHeadersJson: JSON.stringify(nextHeaders),
          writeId,
          updatedBy: authUserRef.current.uid,
          updatedBySession: sessionIdRef.current,
          updatedAt: Date.now()
        },
        { merge: true }
      )
        .then(() => endWriteTrack(true))
        .catch((err) => {
          console.error('Config cloud sync error:', err);
          endWriteTrack(false);
        });
    },
    [beginWriteTrack, endWriteTrack, persistLocalSnapshot]
  );

  /** 同一瀏覽器其他分頁即時同步 */
  const broadcastDaily = useCallback((dateStr, warehouse, routes) => {
    if (!broadcastRef.current) return;
    try {
      broadcastRef.current.postMessage({
        type: 'DAILY_SYNC',
        senderSession: sessionIdRef.current,
        payload: { dateStr, warehouse, routes }
      });
    } catch (_) {}
  }, []);

  /** 將某日某倉「有變動的路線」送出雲端（只寫變動的路線，不覆蓋他人修改的其他路線） */
  const flushDailyDoc = useCallback(
    (docKey) => {
      const entry = dirtyDailyRef.current.get(docKey);
      if (!entry) return;
      if (entry.timer) {
        clearTimeout(entry.timer);
        entry.timer = null;
      }
      // 雲端初次載入完成前不寫入，避免用舊資料覆蓋他人
      if (!cloudReadyRef.current) return;

      const { dateStr, warehouse } = entry;

      if (cloudModeRef.current === 'local') {
        dirtyDailyRef.current.delete(docKey);
        persistLocalSnapshot();
        return;
      }
      if (!firestoreRef.current || !authUserRef.current) return;
      dirtyDailyRef.current.delete(docKey);

      const latestRoutes = latestStateRef.current.dailyRecords?.[dateStr]?.[warehouse] || [];
      const byId = new Map(latestRoutes.map((r) => [r.id, r]));
      // 文件尚未是「單路線合併格式」（新文件或舊版 routesJson）時，整份寫入一次並移除舊欄位
      const isFull = !mapFormatDocKeysRef.current.has(docKey);

      const routesMap = {};
      if (isFull) {
        latestRoutes.forEach((r) => {
          routesMap[sanitizeRouteKey(r.id)] = JSON.parse(JSON.stringify(r));
        });
      } else {
        entry.ids.forEach((id) => {
          const r = byId.get(id);
          if (r) routesMap[sanitizeRouteKey(id)] = JSON.parse(JSON.stringify(r));
        });
      }
      entry.deleted.forEach((id) => {
        if (!byId.has(id)) routesMap[sanitizeRouteKey(id)] = deleteField();
      });

      const writeId = `day_${sessionIdRef.current}_${Date.now()}_${Math.random()
        .toString(36)
        .slice(2, 7)}`;
      recentLocalWriteIdsRef.current.add(writeId);
      loadedV2DocKeysRef.current.add(docKey);
      mapFormatDocKeysRef.current.add(docKey);

      const dailyDocRef = doc(
        firestoreRef.current,
        'artifacts',
        appIdRef.current,
        'public',
        'data',
        'pharma_daily_v2',
        docKey
      );

      const payload = {
        dateStr,
        warehouse,
        routesMap,
        writeId,
        updatedBy: authUserRef.current.uid,
        updatedBySession: sessionIdRef.current,
        updatedAt: Date.now()
      };
      if (isFull) payload.routesJson = deleteField();

      beginWriteTrack();
      setDoc(dailyDocRef, payload, { merge: true })
        .then(() => endWriteTrack(true))
        .catch((err) => {
          console.error('Daily cloud sync error:', err);
          endWriteTrack(false);
        });
    },
    [beginWriteTrack, endWriteTrack, persistLocalSnapshot]
  );

  /** 標記路線有變動，停止輸入約 0.7 秒後才送出（避免每個按鍵都寫一次雲端） */
  const markDailyDirty = useCallback(
    (dateStr, warehouse, changedIds, removedIds) => {
      const docKey = getDailyDocId(dateStr, warehouse);
      const entry = dirtyDailyRef.current.get(docKey) || {
        dateStr,
        warehouse,
        ids: new Set(),
        deleted: new Set(),
        timer: null
      };
      changedIds.forEach((id) => {
        entry.ids.add(id);
        entry.deleted.delete(id);
      });
      removedIds.forEach((id) => {
        entry.deleted.add(id);
        entry.ids.delete(id);
      });
      if (entry.timer) clearTimeout(entry.timer);
      entry.timer = setTimeout(() => flushDailyDoc(docKey), DAILY_WRITE_DEBOUNCE_MS);
      dirtyDailyRef.current.set(docKey, entry);
    },
    [flushDailyDoc]
  );

  /** 立即送出所有待寫入資料（關閉頁面、登出、雲端就緒時呼叫） */
  const flushAllPendingDaily = useCallback(() => {
    Array.from(dirtyDailyRef.current.keys()).forEach((docKey) => flushDailyDoc(docKey));
  }, [flushDailyDoc]);

  // 離開或切到背景時立即送出尚未儲存的內容
  useEffect(() => {
    const flush = () => flushAllPendingDaily();
    const onVisibility = () => {
      if (document.visibilityState === 'hidden') flush();
    };
    window.addEventListener('beforeunload', flush);
    document.addEventListener('visibilitychange', onVisibility);
    return () => {
      window.removeEventListener('beforeunload', flush);
      document.removeEventListener('visibilitychange', onVisibility);
    };
  }, [flushAllPendingDaily]);

  // 每分鐘自動檢查實際今日日期同步
  useEffect(() => {
    const timer = setInterval(() => {
      const current = getTodayDateStr();
      setTodayStr(current);
    }, 60000);
    return () => clearInterval(timer);
  }, []);

  // 登入後才啟動 BroadcastChannel 與 Firebase Firestore 雲端同步（未設定雲端時退回本機模式）
  useEffect(() => {
    if (!isLoggedIn) return undefined;
    let isMounted = true;
    cloudReadyRef.current = false;
    setMediaMode('pending');
    setConnectionId(sessionIdRef.current);
    setSyncStatus('雲端讀取中...');

    /** 遠端路線與本機「尚未送出的編輯」合併：尚未送出的路線以本機為準 */
    const mergeRemoteWithPending = (docKey, dateStr, warehouse, remoteRoutes) => {
      const pend = dirtyDailyRef.current.get(docKey);
      if (!pend || (pend.ids.size === 0 && pend.deleted.size === 0)) return remoteRoutes;
      const local = latestStateRef.current.dailyRecords?.[dateStr]?.[warehouse] || [];
      const localById = new Map(local.map((r) => [r.id, r]));
      const merged = remoteRoutes
        .filter((r) => !pend.deleted.has(r.id))
        .map((r) => (pend.ids.has(r.id) && localById.has(r.id) ? localById.get(r.id) : r));
      pend.ids.forEach((id) => {
        if (!merged.some((r) => r.id === id) && localById.has(id)) {
          merged.push(localById.get(id));
        }
      });
      return sortRoutesByOrder(merged);
    };

    // 1. 建立跨視窗即時同步 BroadcastChannel（以 sessionId 區分不同分頁）
    let bc = null;
    try {
      if (typeof BroadcastChannel !== 'undefined') {
        bc = new BroadcastChannel(BROADCAST_CHANNEL_NAME);
        broadcastRef.current = bc;
        bc.onmessage = (event) => {
          const msg = event.data;
          if (!msg || msg.senderSession === sessionIdRef.current) return;
          if (msg.type === 'CONFIG_SYNC' && msg.payload) {
            if (msg.payload.warehouseConfigs) {
              const normCfg = normalizeAllWarehouseConfigs(msg.payload.warehouseConfigs);
              latestStateRef.current.warehouseConfigs = normCfg;
              setWarehouseConfigs(normCfg);
            }
            if (msg.payload.summaryHeaders) {
              const normHdr = { ...DEFAULT_SUMMARY_HEADERS, ...msg.payload.summaryHeaders };
              latestStateRef.current.summaryHeaders = normHdr;
              setSummaryHeaders(normHdr);
            }
          } else if (msg.type === 'DAILY_SYNC' && msg.payload) {
            const { dateStr, warehouse, routes } = msg.payload;
            if (dateStr && warehouse && Array.isArray(routes)) {
              const docKey = getDailyDocId(dateStr, warehouse);
              const merged = mergeRemoteWithPending(docKey, dateStr, warehouse, routes);
              const prevAll = latestStateRef.current.dailyRecords || {};
              const nextAll = {
                ...prevAll,
                [dateStr]: {
                  ...(prevAll[dateStr] || {}),
                  [warehouse]: merged
                }
              };
              latestStateRef.current.dailyRecords = nextAll;
              setDailyRecords(nextAll);
            }
          }
        };
      }
    } catch (_) {}

    // 2. 連線 Firebase Firestore 雲端同步
    let unsubConfigDoc = null;
    let unsubDailyCol = null;
    let unsubPresence = null;
    let unsubAuth = null;
    let heartbeatTimer = null;
    let boundUid = null;

    const cleanupFirestoreListeners = () => {
      if (unsubConfigDoc) {
        unsubConfigDoc();
        unsubConfigDoc = null;
      }
      if (unsubDailyCol) {
        unsubDailyCol();
        unsubDailyCol = null;
      }
      if (unsubPresence) {
        unsubPresence();
        unsubPresence = null;
      }
      if (heartbeatTimer) {
        clearInterval(heartbeatTimer);
        heartbeatTimer = null;
      }
    };

    /** 本機模式：從 localStorage 載入並以本機儲存運作 */
    const startLocalMode = (statusText) => {
      cloudModeRef.current = 'local';
      setMediaMode('local');
      try {
        const raw = lsGet(LS_STATE_KEY);
        if (raw) {
          const saved = JSON.parse(raw);
          if (saved?.warehouseConfigs) {
            const cfg = normalizeAllWarehouseConfigs(saved.warehouseConfigs);
            latestStateRef.current.warehouseConfigs = cfg;
            setWarehouseConfigs(cfg);
          }
          if (saved?.summaryHeaders) {
            const hdr = { ...DEFAULT_SUMMARY_HEADERS, ...saved.summaryHeaders };
            latestStateRef.current.summaryHeaders = hdr;
            setSummaryHeaders(hdr);
          }
          if (saved?.dailyRecords && typeof saved.dailyRecords === 'object') {
            const mergedAll = { ...saved.dailyRecords, ...(latestStateRef.current.dailyRecords || {}) };
            latestStateRef.current.dailyRecords = mergedAll;
            setDailyRecords(mergedAll);
          }
        }
      } catch (_) {}
      cloudReadyRef.current = true;
      pendingConfigWriteRef.current = null;
      persistLocalSnapshot();
      flushAllPendingDaily();
      if (isMounted) setSyncStatus(statusText);
    };

    const initFirebaseSync = async () => {
      const firebaseConfig = resolveFirebaseConfig();
      if (!firebaseConfig) {
        startLocalMode('本機模式（尚未設定雲端）');
        return;
      }

      try {
        const resolvedAppId = resolveAppId();
        appIdRef.current = resolvedAppId;
        cloudModeRef.current = 'cloud';

        const app = getApps().length > 0 ? getApp() : initializeApp(firebaseConfig);
        const auth = getAuth(app);
        const db = getFirestore(app);
        firestoreRef.current = db;

        // 先完成身分驗證，若自訂 Token 失效則自動退回匿名登入
        const initialToken = resolveInitialAuthToken();
        if (initialToken) {
          try {
            await signInWithCustomToken(auth, initialToken);
          } catch (tokenErr) {
            console.error('Custom token sign-in failed, using anonymous auth:', tokenErr);
            await signInAnonymously(auth);
          }
        } else {
          await signInAnonymously(auth);
        }
        if (!isMounted) return;

        unsubAuth = onAuthStateChanged(auth, (user) => {
          if (!user || !isMounted) return;
          authUserRef.current = user;
          setConnectionId(user.uid);
          setMediaMode('cloud');

          // 避免重複掛載監聽器
          if (boundUid === user.uid) return;
          boundUid = user.uid;
          cleanupFirestoreListeners();

          let initialConfigLoaded = false;
          let initialDailyLoaded = false;
          const checkInitialReady = () => {
            if (initialConfigLoaded && initialDailyLoaded) {
              if (!cloudReadyRef.current) {
                cloudReadyRef.current = true;
                flushAllPendingDaily();
              }
              if (inFlightWritesRef.current === 0) setSyncStatus('雲端同步中');
            }
          };

          // 若驗證完成前已有待寫入設定，立即補寫上雲端
          if (pendingConfigWriteRef.current) {
            const pendingCfg = pendingConfigWriteRef.current;
            pendingConfigWriteRef.current = null;
            pushConfigToCloud(pendingCfg.warehouseConfigs, pendingCfg.summaryHeaders);
          }

          // 監聽設定、標題與舊版歷史資料文件
          const sharedDocRef = doc(
            db,
            'artifacts',
            resolvedAppId,
            'public',
            'data',
            'pharma_state',
            'shared_main'
          );

          unsubConfigDoc = onSnapshot(
            sharedDocRef,
            (snap) => {
              if (!isMounted) return;
              initialConfigLoaded = true;

              if (snap.exists()) {
                const data = snap.data();
                // 僅略過本分頁剛送出的同一筆 writeId，重開網頁時必定完整載入
                const isOwnEcho =
                  data?.writeId && recentLocalWriteIdsRef.current.has(data.writeId);

                if (data && !isOwnEcho) {
                  if (data.warehouseConfigsJson) {
                    try {
                      const parsedCfg = normalizeAllWarehouseConfigs(
                        JSON.parse(data.warehouseConfigsJson)
                      );
                      latestStateRef.current.warehouseConfigs = parsedCfg;
                      setWarehouseConfigs(parsedCfg);
                    } catch (_) {}
                  }
                  if (data.summaryHeadersJson) {
                    try {
                      const parsedHdr = {
                        ...DEFAULT_SUMMARY_HEADERS,
                        ...JSON.parse(data.summaryHeadersJson)
                      };
                      latestStateRef.current.summaryHeaders = parsedHdr;
                      setSummaryHeaders(parsedHdr);
                    } catch (_) {}
                  }
                  // 相容讀取先前已存入 shared_main 的歷史配送紀錄
                  if (data.dailyRecordsJson) {
                    try {
                      const legacyRec = JSON.parse(data.dailyRecordsJson);
                      if (legacyRec && typeof legacyRec === 'object') {
                        let mergedAny = false;
                        const nextAll = { ...(latestStateRef.current.dailyRecords || {}) };
                        Object.entries(legacyRec).forEach(([dStr, dayObj]) => {
                          if (!dayObj || typeof dayObj !== 'object') return;
                          Object.entries(dayObj).forEach(([wh, rList]) => {
                            const docKey = getDailyDocId(dStr, wh);
                            if (loadedV2DocKeysRef.current.has(docKey)) return;
                            if (!Array.isArray(rList)) return;
                            nextAll[dStr] = {
                              ...(nextAll[dStr] || {}),
                              [wh]: rList.map((r, idx) => ({
                                ...r,
                                order: Number.isFinite(r.order) ? r.order : idx
                              }))
                            };
                            mergedAny = true;
                          });
                        });
                        if (mergedAny) {
                          latestStateRef.current.dailyRecords = nextAll;
                          setDailyRecords(nextAll);
                        }
                      }
                    } catch (_) {}
                  }
                }
              }

              checkInitialReady();
            },
            (err) => {
              console.error('Shared config snapshot error:', err);
              initialConfigLoaded = true;
              if (isMounted) setSyncStatus('雲端同步重試中');
            }
          );

          // 監聽逐日逐倉配送明細集合（即時雙向雲端同步）
          const dailyColRef = collection(
            db,
            'artifacts',
            resolvedAppId,
            'public',
            'data',
            'pharma_daily_v2'
          );

          unsubDailyCol = onSnapshot(
            dailyColRef,
            (qs) => {
              if (!isMounted) return;

              let nextAll = null;
              qs.docChanges().forEach((change) => {
                if (change.type === 'removed') return;
                const dData = change.doc.data();
                if (!dData || !dData.dateStr || !dData.warehouse) return;

                loadedV2DocKeysRef.current.add(change.doc.id);
                if (dData.routesMap && typeof dData.routesMap === 'object') {
                  mapFormatDocKeysRef.current.add(change.doc.id);
                }

                // 若為本分頁剛寫入的回傳則不重複覆蓋輸入游標，重開網頁時則必定載入
                if (dData.writeId && recentLocalWriteIdsRef.current.has(dData.writeId)) {
                  return;
                }

                const remoteRoutes = parseDailyDocRoutes(dData);
                if (!remoteRoutes) return;

                if (!nextAll) nextAll = { ...(latestStateRef.current.dailyRecords || {}) };
                const merged = mergeRemoteWithPending(
                  change.doc.id,
                  dData.dateStr,
                  dData.warehouse,
                  remoteRoutes
                );
                nextAll[dData.dateStr] = {
                  ...(nextAll[dData.dateStr] || {}),
                  [dData.warehouse]: merged
                };
              });

              if (nextAll) {
                latestStateRef.current.dailyRecords = nextAll;
                setDailyRecords(nextAll);
              }

              initialDailyLoaded = true;
              checkInitialReady();
            },
            (err) => {
              console.error('Daily records snapshot error:', err);
              initialDailyLoaded = true;
              if (isMounted) setSyncStatus('雲端同步重試中');
            }
          );

          // 在線人數心跳同步
          const presenceDocRef = doc(
            db,
            'artifacts',
            resolvedAppId,
            'public',
            'data',
            'pharma_presence',
            user.uid
          );
          const sendBeat = () => {
            if (!authUserRef.current) return;
            setDoc(presenceDocRef, { uid: user.uid, lastSeen: Date.now() }, { merge: true }).catch(
              () => {}
            );
          };
          sendBeat();
          heartbeatTimer = setInterval(sendBeat, 25000);

          const presenceColRef = collection(
            db,
            'artifacts',
            resolvedAppId,
            'public',
            'data',
            'pharma_presence'
          );
          unsubPresence = onSnapshot(
            presenceColRef,
            (qs) => {
              if (!isMounted) return;
              const cutoff = Date.now() - 75000;
              let active = 0;
              qs.forEach((d) => {
                const info = d.data();
                if (info && info.lastSeen >= cutoff) active += 1;
              });
              setOnlineUsers(Math.max(1, active));
            },
            (err) => {
              console.error('Presence snapshot error:', err);
            }
          );
        });
      } catch (err) {
        console.error('Firebase initialization error:', err);
        if (isMounted) startLocalMode('雲端連線失敗（暫存於本機）');
      }
    };

    initFirebaseSync();

    return () => {
      isMounted = false;
      flushAllPendingDaily();
      if (bc) bc.close();
      broadcastRef.current = null;
      cleanupFirestoreListeners();
      if (unsubAuth) unsubAuth();
    };
  }, [isLoggedIn, pushConfigToCloud, flushAllPendingDaily, persistLocalSnapshot]);

  /** 解析指定日期與倉別的路線列表（支援傳入指定資料源） */
  const resolveRoutesFromSources = useCallback((dateStr, warehouse, recSource, cfgSource) => {
    const existing = recSource?.[dateStr]?.[warehouse];
    if (Array.isArray(existing)) {
      const { dayNum } = getWeekdayInfo(dateStr);
      if (dayNum === 0 || dayNum === 6) {
        return existing.filter((r) => {
          if (r.isManualAdd || hasRouteUserActivity(r)) return true;
          if (dayNum === 0) return false;
          if (dayNum === 6 && r.vehicleType === 'GDP溫控車') return false;
          return true;
        });
      }
      return existing;
    }
    return createDefaultRoutesForDateWarehouse(dateStr, warehouse, cfgSource[warehouse]);
  }, []);

  /** 取得指定日期與倉別的路線列表（供畫面渲染與查詢使用） */
  const getRoutesForDateWarehouse = useCallback(
    (dateStr, warehouse, customRecords = null, customConfigs = null) => {
      return resolveRoutesFromSources(
        dateStr,
        warehouse,
        customRecords || dailyRecords,
        customConfigs || warehouseConfigs
      );
    },
    [dailyRecords, warehouseConfigs, resolveRoutesFromSources]
  );

  /** 取得最新即時路線列表（供輸入事件寫入前讀取，避免快速輸入掉字） */
  const getLatestRoutesForMutation = useCallback(
    (dateStr, warehouse) => {
      return resolveRoutesFromSources(
        dateStr,
        warehouse,
        latestStateRef.current.dailyRecords,
        latestStateRef.current.warehouseConfigs
      );
    },
    [resolveRoutesFromSources]
  );

  /** 儲存單一日期＋倉別路線：立即更新畫面，並只把「有變動的路線」延遲送出雲端 */
  const saveRecordToCloud = useCallback(
    (dateStr, warehouse, nextRoutesRaw) => {
      const prevAll = latestStateRef.current.dailyRecords || {};
      const prevRoutes = resolveRoutesFromSources(
        dateStr,
        warehouse,
        prevAll,
        latestStateRef.current.warehouseConfigs
      );
      const nextRoutes = nextRoutesRaw.map((r, idx) => ({ ...r, order: idx }));

      const prevJsonById = new Map(prevRoutes.map((r) => [r.id, JSON.stringify(r)]));
      const nextIds = new Set(nextRoutes.map((r) => r.id));
      const changedIds = nextRoutes
        .filter((r) => prevJsonById.get(r.id) !== JSON.stringify(r))
        .map((r) => r.id);
      const removedIds = prevRoutes.filter((r) => !nextIds.has(r.id)).map((r) => r.id);

      const nextAll = {
        ...prevAll,
        [dateStr]: {
          ...(prevAll[dateStr] || {}),
          [warehouse]: nextRoutes
        }
      };
      latestStateRef.current.dailyRecords = nextAll;
      setDailyRecords(nextAll);
      broadcastDaily(dateStr, warehouse, nextRoutes);

      if (changedIds.length > 0 || removedIds.length > 0) {
        markDailyDirty(dateStr, warehouse, changedIds, removedIds);
      }
    },
    [resolveRoutesFromSources, broadcastDaily, markDailyDirty]
  );

  /** 登入成功：套用身份權限並導向預設分頁 */
  const handleLogin = (newSession, password) => {
    setSession(newSession);
    ssSet(SS_LOGIN_KEY, JSON.stringify({ identity: newSession.identity, password }));
    lsSet(LS_LAST_IDENTITY_KEY, newSession.identity);
    const wh = newSession.role === 'admin' ? '正光' : newSession.warehouse;
    setActiveMainTab(newSession.role === 'admin' ? 'summary' : 'driver');
    setSummarySubTab(wh);
    setManualSubTab(wh);
    setDriverSubTab(wh);
    setDriverRouteId('');
    setQueryWarehouse(newSession.role === 'admin' ? '全選' : newSession.warehouse);
    setQueryVehicleType(newSession.role === 'admin' ? '全選' : newSession.vehicleType);
    setQueryDistributor('全選');
    setAppliedQuery(null);
    setShowSettingsModal(false);
    setShowHeaderModal(false);
  };

  const handleLogout = () => {
    flushAllPendingDaily();
    ssRemove(SS_LOGIN_KEY);
    setShowSettingsModal(false);
    setShowHeaderModal(false);
    setSession(null);
  };

  // 切換左上角三大分頁：點入「配送彙整表」或「手輸專區」時預設顯示在「正光」
  const handleSwitchMainTab = (tabKey) => {
    setActiveMainTab(tabKey);
    if (tabKey === 'driver') {
      setDriverSubTab(defaultWarehouse);
      setDriverRouteId('');
    } else if (tabKey === 'summary') {
      setSummarySubTab(defaultWarehouse);
    } else if (tabKey === 'manual') {
      setManualSubTab(defaultWarehouse);
    } else if (tabKey === 'query' && !appliedQuery) {
      setAppliedQuery({
        startDate: queryStartDate,
        endDate: queryEndDate,
        granularity: queryGranularity,
        vehicleType: queryVehicleType,
        warehouse: queryWarehouse,
        distributor: queryDistributor
      });
    }
  };

  // ==========================================
  // 路線與門市欄位更新操作
  // ==========================================

  const updateRouteField = (dateStr, warehouse, routeId, field, value) => {
    const currentRoutes = getLatestRoutesForMutation(dateStr, warehouse);
    const whCfg = latestStateRef.current.warehouseConfigs[warehouse];
    const updated = currentRoutes.map((r) => {
      if (r.id !== routeId) return r;
      if (field === 'vehicleType') {
        // 切換車型時同步帶入對應排程（若尚未填寫門市箱數）
        const hasAnyBox = (r.stores || []).some(
          (st) =>
            Number(st.boxes) > 0 ||
            Number(st.exposedBoxes) > 0 ||
            Number(st.transferBoxes) > 0 ||
            Number(st.otherBoxes) > 0 || Number(st.recycleBoxes) > 0
        );
        return {
          ...r,
          vehicleType: value,
          vehicleIndex: 0,
          customCapacity: '',
          stores: hasAnyBox
            ? r.stores
            : getScheduledStoresForRoute(dateStr, warehouse, value, whCfg, r.id)
        };
      }
      return { ...r, [field]: value };
    });
    saveRecordToCloud(dateStr, warehouse, updated);
  };

  const updateRouteOverrideField = (dateStr, warehouse, routeId, ovField, value) => {
    const currentRoutes = getLatestRoutesForMutation(dateStr, warehouse);
    const updated = currentRoutes.map((r) => {
      if (r.id !== routeId) return r;
      return {
        ...r,
        manualOverrides: {
          ...(r.manualOverrides || {}),
          [ovField]: value
        }
      };
    });
    saveRecordToCloud(dateStr, warehouse, updated);
  };

  const updateStoreField = (dateStr, warehouse, routeId, storeId, field, value) => {
    const currentRoutes = getLatestRoutesForMutation(dateStr, warehouse);
    const updated = currentRoutes.map((r) => {
      if (r.id !== routeId) return r;
      const nextStores = (r.stores || []).map((st) =>
        st.id === storeId ? { ...st, [field]: value } : st
      );
      // 第一家店填入到店時間時，自動同步到「至第一店時間」格子
      const syncFirst =
        field === 'arriveTime' &&
        nextStores[0] &&
        nextStores[0].id === storeId &&
        String(value ?? '').trim() !== '';
      return {
        ...r,
        stores: nextStores,
        ...(syncFirst ? { arriveFirstStore: value } : {})
      };
    });
    saveRecordToCloud(dateStr, warehouse, updated);
  };

  const addStoreRowToRoute = (dateStr, warehouse, routeId) => {
    const currentRoutes = getLatestRoutesForMutation(dateStr, warehouse);
    const updated = currentRoutes.map((r) => {
      if (r.id !== routeId) return r;
      const newStore = {
        id: `st_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
        name: '',
        arriveTime: '',
        boxes: '',
        exposedBoxes: '',
        transferBoxes: '',
        otherBoxes: '',
      recycleBoxes: ''
      };
      return {
        ...r,
        stores: [...(r.stores || []), newStore]
      };
    });
    saveRecordToCloud(dateStr, warehouse, updated);
  };

  const removeStoreRowFromRoute = (dateStr, warehouse, routeId, storeId) => {
    const currentRoutes = getLatestRoutesForMutation(dateStr, warehouse);
    const updated = currentRoutes.map((r) => {
      if (r.id !== routeId) return r;
      return {
        ...r,
        stores: (r.stores || []).filter((st) => st.id !== storeId)
      };
    });
    saveRecordToCloud(dateStr, warehouse, updated);
  };

  const applySchedulePresetToRoute = (dateStr, warehouse, routeId, rule) => {
    const names = parseStoreListText(rule.storesText);
    const currentRoutes = getLatestRoutesForMutation(dateStr, warehouse);
    const updated = currentRoutes.map((r) => {
      if (r.id !== routeId) return r;
      return {
        ...r,
        vehicleType: rule.vehicleType,
        stores: names.map((name, idx) => ({
          id: `st_${Date.now()}_${idx}`,
          name,
          arriveTime: '',
          boxes: '',
          exposedBoxes: '',
          transferBoxes: '',
          otherBoxes: '',
      recycleBoxes: ''
        }))
      };
    });
    saveRecordToCloud(dateStr, warehouse, updated);
    showToast(`已套用「${rule.label || rule.vehicleType}」排程店名`, 'success');
  };

  const addNewRoute = (dateStr, warehouse, defaultType = '常溫車') => {
    if (!isAdmin) return;
    const whCfg =
      latestStateRef.current.warehouseConfigs[warehouse] || createBlankWarehouseConfig();
    const currentRoutes = getLatestRoutesForMutation(dateStr, warehouse);
    const nextNo = String(currentRoutes.length + 1);
    const defaultDistributor =
      Array.isArray(whCfg.distributors) && whCfg.distributors.length > 0
        ? whCfg.distributors[0]
        : '創新';
    const newRoute = {
      id: `route_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
      order: currentRoutes.length,
      routeNo: nextNo,
      vehicleType: defaultType,
      vehicleIndex: 0,
      isManualAdd: true,
      distributor: defaultDistributor,
      customCapacity: '',
      departTime: '',
      arriveXiushui: '',
      departXiushui: '',
      arriveFirstStore: '',
      returnDaduTime: '',
      stackingDuration: whCfg.defaultStacking || '00:30',
      unloadingDuration: whCfg.defaultUnloading || '00:30',
      manualOverrides: {
        actualBoxes: '',
        firstStoreTime: '',
        lastStoreTime: '',
        toFirstStoreDuration: '',
        toXiushuiDuration: '',
        xiushuiToFirstDuration: '',
        returnDaduDuration: '',
        mileage: '',
        freight: '',
        manualOverload: false
      },
      stores: getScheduledStoresForRoute(dateStr, warehouse, defaultType, whCfg, `new_${nextNo}`)
    };
    saveRecordToCloud(dateStr, warehouse, [...currentRoutes, newRoute]);
    showToast(`已新增路線 ${nextNo}（${defaultType}）`, 'success');
  };

  const deleteRoute = (dateStr, warehouse, routeId) => {
    if (!isAdmin) return;
    const currentRoutes = getLatestRoutesForMutation(dateStr, warehouse);
    const filtered = currentRoutes
      .filter((r) => r.id !== routeId)
      .map((r, idx) => ({ ...r, routeNo: String(idx + 1) }));
    saveRecordToCloud(dateStr, warehouse, filtered);
    showToast('已刪除該路線', 'info');
  };

  // 手輸專區藥局明細表：按 Enter 直接跳下一列同欄位（若到底則跳右方下一欄第1列）
  const handleStoreCellKeyDown = (e, routeId, rowIdx, colKey, currentStore, wh = null) => {
    if (e.key !== 'Enter') return;
    e.preventDefault();

    if (colKey === 'arriveTime') {
      const formatted = normalizeTimeInput(e.currentTarget.value);
      if (formatted !== currentStore.arriveTime) {
        updateStoreField(
          selectedDate,
          wh || manualSubTab,
          routeId,
          currentStore.id,
          'arriveTime',
          formatted
        );
      }
    }

    const targetRow = e.shiftKey ? rowIdx - 1 : rowIdx + 1;
    let nextInput = document.querySelector(
      `input[data-route-id="${routeId}"][data-row-idx="${targetRow}"][data-col-key="${colKey}"]`
    );

    if (!nextInput && !e.shiftKey) {
      const nextColIdx = STORE_INPUT_COLS.indexOf(colKey) + 1;
      if (nextColIdx < STORE_INPUT_COLS.length) {
        const nextColKey = STORE_INPUT_COLS[nextColIdx];
        nextInput = document.querySelector(
          `input[data-route-id="${routeId}"][data-row-idx="0"][data-col-key="${nextColKey}"]`
        );
      }
    }

    if (nextInput) {
      nextInput.focus();
      nextInput.select();
    }
  };

  // ==========================================
  // 三倉設定視窗操作（大樹、佑全、正光）
  // ==========================================

  const openSettingsModal = () => {
    setDraftConfigs(JSON.parse(JSON.stringify(warehouseConfigs)));
    const currentWh =
      activeMainTab === 'manual'
        ? manualSubTab
        : activeMainTab === 'summary'
        ? summarySubTab
        : '正光';
    setSettingsModalTab(WAREHOUSES.includes(currentWh) ? currentWh : '正光');
    setShowSettingsModal(true);
  };

  const updateDraftWarehouse = (wh, updater) => {
    setDraftConfigs((prev) => ({
      ...prev,
      [wh]: updater(prev[wh] || createBlankWarehouseConfig())
    }));
  };

  const addDraftVehicle = (wh, listKey) => {
    updateDraftWarehouse(wh, (cfg) => ({
      ...cfg,
      [listKey]: [
        ...(cfg[listKey] || []),
        {
          id: `v_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
          plate: '',
          driver: '',
          tonnage: '',
          capacity: '',
          freight: '',
          startDate: ''
        }
      ]
    }));
  };

  const updateDraftVehicleField = (wh, listKey, vehicleId, field, value) => {
    updateDraftWarehouse(wh, (cfg) => ({
      ...cfg,
      [listKey]: (cfg[listKey] || []).map((v) =>
        v.id === vehicleId ? { ...v, [field]: value } : v
      )
    }));
  };

  const removeDraftVehicle = (wh, listKey, vehicleId) => {
    updateDraftWarehouse(wh, (cfg) => ({
      ...cfg,
      [listKey]: (cfg[listKey] || []).filter((v) => v.id !== vehicleId)
    }));
  };

  const addDraftScheduleRule = (wh) => {
    updateDraftWarehouse(wh, (cfg) => ({
      ...cfg,
      scheduleRules: [
        ...(cfg.scheduleRules || []),
        {
          id: `sr_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
          label: '自訂排程店名',
          vehicleType: '常溫車',
          days: [1, 2, 3, 4, 5],
          storesText: ''
        }
      ]
    }));
  };

  const updateDraftScheduleRule = (wh, ruleId, field, value) => {
    updateDraftWarehouse(wh, (cfg) => ({
      ...cfg,
      scheduleRules: (cfg.scheduleRules || []).map((r) =>
        r.id === ruleId ? { ...r, [field]: value } : r
      )
    }));
  };

  const toggleDraftScheduleDay = (wh, ruleId, dayNum) => {
    updateDraftWarehouse(wh, (cfg) => ({
      ...cfg,
      scheduleRules: (cfg.scheduleRules || []).map((r) => {
        if (r.id !== ruleId) return r;
        const currentDays = Array.isArray(r.days) ? r.days : [];
        const nextDays = currentDays.includes(dayNum)
          ? currentDays.filter((d) => d !== dayNum)
          : [...currentDays, dayNum];
        return { ...r, days: nextDays };
      })
    }));
  };

  const removeSingleStoreFromRule = (wh, ruleId, storeToRemove) => {
    updateDraftWarehouse(wh, (cfg) => ({
      ...cfg,
      scheduleRules: (cfg.scheduleRules || []).map((r) => {
        if (r.id !== ruleId) return r;
        const nextList = parseStoreListText(r.storesText).filter((s) => s !== storeToRemove);
        return { ...r, storesText: nextList.join('、') };
      })
    }));
  };

  const removeDraftScheduleRule = (wh, ruleId) => {
    updateDraftWarehouse(wh, (cfg) => ({
      ...cfg,
      scheduleRules: (cfg.scheduleRules || []).filter((r) => r.id !== ruleId)
    }));
  };

  const addDraftDistributor = (wh) => {
    const val = (newDistributorInputs[wh] || '').trim();
    if (!val) return;
    updateDraftWarehouse(wh, (cfg) => {
      const existing = Array.isArray(cfg.distributors) ? cfg.distributors : [];
      if (existing.includes(val)) return cfg;
      return {
        ...cfg,
        distributors: [...existing, val]
      };
    });
    setNewDistributorInputs((prev) => ({ ...prev, [wh]: '' }));
  };

  const removeDraftDistributor = (wh, distName) => {
    updateDraftWarehouse(wh, (cfg) => ({
      ...cfg,
      distributors: (cfg.distributors || []).filter((d) => d !== distName)
    }));
  };

  /** 儲存三倉設定並直接同步帶入大樹、佑全、正光三分頁 */
  /** 按「儲存並雲端同步」：若有新增專車，先詢問開始日期 */
  const requestSaveWarehouseConfigs = () => {
    if (!isAdmin) return;
    const items = [];
    WAREHOUSES.forEach((wh) => {
      [
        ['normalVehicles', '常溫車'],
        ['gdpVehicles', 'GDP溫控車']
      ].forEach(([listKey, label]) => {
        (draftConfigs[wh]?.[listKey] || []).forEach((v) => {
          if (!isVehicleConfigured(v)) return;
          const saved = (warehouseConfigs[wh]?.[listKey] || []).find((s) => s.id === v.id);
          if (saved && isVehicleConfigured(saved)) return; // 原有車輛，不是新增
          items.push({
            wh,
            listKey,
            label,
            id: v.id,
            plate: v.plate || '',
            driver: v.driver || '',
            startDate: v.startDate || selectedDate
          });
        });
      });
    });
    if (items.length === 0) {
      handleSaveWarehouseConfigs();
      return;
    }
    setNewVehicleDialog({ items });
  };

  const confirmNewVehicleDates = () => {
    if (!newVehicleDialog) return;
    const items = newVehicleDialog.items;
    if (items.some((it) => !it.startDate)) {
      showToast('請為每台新增專車選擇開始日期', 'info');
      return;
    }
    const nextDraft = JSON.parse(JSON.stringify(draftConfigs));
    items.forEach((it) => {
      const v = (nextDraft[it.wh]?.[it.listKey] || []).find((x) => x.id === it.id);
      if (v) v.startDate = it.startDate;
    });
    setDraftConfigs(nextDraft);
    setNewVehicleDialog(null);
    handleSaveWarehouseConfigs(nextDraft, items);
  };

  const handleSaveWarehouseConfigs = (overrideDraft = null, newItems = []) => {
    if (!isAdmin) return;
    const normalizedConfigs = normalizeAllWarehouseConfigs(overrideDraft || draftConfigs);
    latestStateRef.current.warehouseConfigs = normalizedConfigs;
    setWarehouseConfigs(normalizedConfigs);

    const dayEntry = { ...((latestStateRef.current.dailyRecords || {})[selectedDate] || {}) };
    const { dayNum } = getWeekdayInfo(selectedDate);

    WAREHOUSES.forEach((wh) => {
      const nextCfg = normalizedConfigs[wh];
      const existingRoutes = Array.isArray(dayEntry[wh])
        ? dayEntry[wh].filter((r) => {
            if (r.isManualAdd || hasRouteUserActivity(r)) return true;
            if (dayNum === 0) return false;
            if (dayNum === 6 && r.vehicleType === 'GDP溫控車') return false;
            return true;
          })
        : createDefaultRoutesForDateWarehouse(selectedDate, wh, nextCfg);

      const syncVehicleTypeRoutes = (vType, cfgVehicles) => {
        const isScheduledToday =
          vType === '常溫車' ? dayNum !== 0 : dayNum !== 0 && dayNum !== 6;
        // 只計算「開始日期已到」的車輛，並保留其在設定清單中的原始序號
        const anyConfigured = (cfgVehicles || []).some(isVehicleConfigured);
        const activeIdx = (cfgVehicles || [])
          .map((v, i) => ({ v, i }))
          .filter(({ v }) => isVehicleConfigured(v) && isVehicleActiveOnDate(v, selectedDate))
          .map(({ i }) => i);
        const activeVehicles = activeIdx;
        const sameTypeExisting = existingRoutes.filter((r) => r.vehicleType === vType);
        const targetCount = isScheduledToday
          ? Math.max(
              activeVehicles.length,
              sameTypeExisting.length > 0 ? sameTypeExisting.length : anyConfigured ? 0 : 1
            )
          : sameTypeExisting.length;
        const defaultDist =
          Array.isArray(nextCfg.distributors) && nextCfg.distributors.length > 0
            ? nextCfg.distributors[0]
            : '創新';

        const result = [];
        for (let i = 0; i < targetCount; i += 1) {
          const oldRoute = sameTypeExisting[i];
          if (oldRoute) {
            const hasEnteredStoreData = (oldRoute.stores || []).some(
              (st) =>
                (st.arriveTime && st.arriveTime.trim()) ||
                Number(st.boxes) > 0 ||
                Number(st.exposedBoxes) > 0 ||
                Number(st.transferBoxes) > 0 ||
                Number(st.otherBoxes) > 0 || Number(st.recycleBoxes) > 0
            );
            result.push({
              ...oldRoute,
              vehicleIndex: activeIdx[i] ?? i,
              distributor: oldRoute.distributor || defaultDist,
              stackingDuration:
                nextCfg.defaultStacking || oldRoute.stackingDuration || '00:30',
              unloadingDuration:
                nextCfg.defaultUnloading || oldRoute.unloadingDuration || '00:30',
              stores: hasEnteredStoreData
                ? oldRoute.stores
                : getScheduledStoresForRoute(selectedDate, wh, vType, nextCfg, oldRoute.id)
            });
          } else {
            result.push({
              id: `route_${vType}_${selectedDate}_${wh}_${i}_${Date.now()}`,
              routeNo: '1',
              vehicleType: vType,
              vehicleIndex: activeIdx[i] ?? i,
              distributor: defaultDist,
              customCapacity: '',
              departTime: '',
              arriveXiushui: '',
              departXiushui: '',
              arriveFirstStore: '',
              returnDaduTime: '',
              stackingDuration: nextCfg.defaultStacking || '00:30',
              unloadingDuration: nextCfg.defaultUnloading || '00:30',
              manualOverrides: {
                actualBoxes: '',
                firstStoreTime: '',
                lastStoreTime: '',
                toFirstStoreDuration: '',
                toXiushuiDuration: '',
                xiushuiToFirstDuration: '',
                returnDaduDuration: '',
                mileage: '',
                freight: '',
                manualOverload: false
              },
              stores: getScheduledStoresForRoute(
                selectedDate,
                wh,
                vType,
                nextCfg,
                `${selectedDate}_${wh}_${i}`
              )
            });
          }
        }
        return result;
      };

      const mergedRoutes = [
        ...syncVehicleTypeRoutes('常溫車', nextCfg.normalVehicles),
        ...syncVehicleTypeRoutes('GDP溫控車', nextCfg.gdpVehicles)
      ].map((r, idx) => ({ ...r, routeNo: String(idx + 1) }));

      dayEntry[wh] = mergedRoutes;
    });

    pushConfigToCloud(normalizedConfigs, latestStateRef.current.summaryHeaders);
    WAREHOUSES.forEach((wh) => {
      saveRecordToCloud(selectedDate, wh, dayEntry[wh]);
    });

    // 新增專車：已存檔且日期 >= 開始日期的日子，補上該車的路線（其他日期不受影響）
    (newItems || []).forEach((it) => {
      const list = normalizedConfigs[it.wh]?.[it.listKey] || [];
      const vIdx = list.findIndex((v) => v.id === it.id);
      if (vIdx < 0) return;
      const vType = it.listKey === 'normalVehicles' ? '常溫車' : 'GDP溫控車';
      Object.keys(latestStateRef.current.dailyRecords || {}).forEach((d) => {
        if (d < it.startDate || d === selectedDate) return;
        const saved = latestStateRef.current.dailyRecords[d]?.[it.wh];
        if (!Array.isArray(saved)) return;
        const has = saved.some(
          (r) =>
            r.vehicleType === vType &&
            (Number.isInteger(r.vehicleIndex) ? r.vehicleIndex : 0) === vIdx
        );
        if (has) return;
        const tpl = createDefaultRoutesForDateWarehouse(d, it.wh, normalizedConfigs[it.wh]).find(
          (r) => r.vehicleType === vType && r.vehicleIndex === vIdx
        );
        if (!tpl) return;
        saveRecordToCloud(d, it.wh, [
          ...saved,
          {
            ...tpl,
            id: `route_${vType}_${d}_${it.wh}_v${vIdx}_${Date.now()}`,
            routeNo: String(saved.length + 1)
          }
        ]);
      });
    });

    setShowSettingsModal(false);
    showToast('已儲存設定並自動帶入大樹、佑全、正光三分頁！', 'success');
  };

  // 儲存自訂表格標題
  const handleSaveHeaders = () => {
    if (!isAdmin) return;
    const cleaned = {};
    SUMMARY_HEADER_KEYS.forEach((k) => {
      cleaned[k] = (draftHeaders[k] || '').trim() || DEFAULT_SUMMARY_HEADERS[k];
    });
    latestStateRef.current.summaryHeaders = cleaned;
    setSummaryHeaders(cleaned);
    pushConfigToCloud(latestStateRef.current.warehouseConfigs, cleaned);
    setShowHeaderModal(false);
    showToast('表格標題已更新並雲端同步', 'success');
  };

  // ==========================================
  // 衍生運算資料：配送彙整表、手輸專區、查詢區
  // ==========================================

  // 取得某倉可選配送商清單
  const getDistributorOptionsForWarehouse = useCallback(
    (wh) => {
      const custom = warehouseConfigs?.[wh]?.distributors || [];
      const set = new Set([...custom, ...BASE_DISTRIBUTORS]);
      return Array.from(set).filter(Boolean);
    },
    [warehouseConfigs]
  );

  // 所有配送商下拉選項（供查詢區使用）
  const allDistributorOptions = useMemo(() => {
    const set = new Set(BASE_DISTRIBUTORS);
    WAREHOUSES.forEach((wh) => {
      (warehouseConfigs?.[wh]?.distributors || []).forEach((d) => {
        if (d) set.add(d);
      });
    });
    return Array.from(set);
  }, [warehouseConfigs]);

  // 配送彙整表目前小分頁路線與計算結果
  const summaryRoutes = useMemo(
    () => filterRoutesForSession(getRoutesForDateWarehouse(selectedDate, summarySubTab)),
    [getRoutesForDateWarehouse, filterRoutesForSession, selectedDate, summarySubTab]
  );

  const summaryComputedList = useMemo(() => {
    const whCfg = warehouseConfigs[summarySubTab];
    return summaryRoutes.map((route) => ({
      route,
      metrics: computeRouteMetrics(route, whCfg, summarySubTab)
    }));
    // mileageVersion：實際道路里程查詢完成後需重新計算
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [summaryRoutes, warehouseConfigs, summarySubTab, mileageVersion]);

  // 背景查詢「實際道路里程」（結果會快取，之後不再重複查詢）
  useEffect(() => {
    if (!isLoggedIn) return undefined;
    const pending = [];
    summaryComputedList.forEach(({ metrics }) => {
      if (
        metrics.mileageSource === 'estimate' &&
        metrics.mileageChainKey &&
        !pending.some((p) => p.key === metrics.mileageChainKey)
      ) {
        pending.push({ key: metrics.mileageChainKey, nodes: metrics.mileageNodes });
      }
    });
    if (pending.length === 0) return undefined;
    (async () => {
      let changed = false;
      for (const p of pending) {
        const result = await fetchRoadKmForChain(p.key, p.nodes);
        if (result !== 'skip') changed = true;
      }
      if (changed) setMileageVersion((v) => v + 1);
    })();
    return undefined;
  }, [summaryComputedList, isLoggedIn]);

  const summaryTotals = useMemo(() => {
    const cap = summaryComputedList.reduce((acc, item) => acc + item.metrics.capacity, 0);
    const act = summaryComputedList.reduce((acc, item) => acc + item.metrics.actualBoxes, 0);
    const workMin = summaryComputedList.reduce(
      (acc, item) => acc + item.metrics.workDurationMin,
      0
    );
    const totalMin = summaryComputedList.reduce(
      (acc, item) => acc + item.metrics.totalDurationMin,
      0
    );
    const rawMileageSum = summaryComputedList.reduce(
      (acc, item) => acc + item.metrics.mileage,
      0
    );
    const mileageSum = Math.round(rawMileageSum * 10) / 10;
    const freightSum = summaryComputedList.reduce((acc, item) => acc + item.metrics.freight, 0);
    const rate = cap > 0 ? `${((act / cap) * 100).toFixed(1)}%` : '0.0%';
    return {
      cap,
      act,
      rate,
      workStr: formatMinutesToHHMM(workMin),
      totalStr: formatMinutesToHHMM(totalMin),
      mileageSum,
      freightSum
    };
  }, [summaryComputedList]);

  // 手輸專區目前小分頁路線與計算結果
  const manualRoutes = useMemo(
    () => filterRoutesForSession(getRoutesForDateWarehouse(selectedDate, manualSubTab)),
    [getRoutesForDateWarehouse, filterRoutesForSession, selectedDate, manualSubTab]
  );

  const manualComputedList = useMemo(() => {
    const whCfg = warehouseConfigs[manualSubTab];
    return manualRoutes.map((route) => ({
      route,
      metrics: computeRouteMetrics(route, whCfg, manualSubTab)
    }));
  }, [manualRoutes, warehouseConfigs, manualSubTab]);

  // 運務士專區目前倉別路線與計算結果
  const driverRoutes = useMemo(
    () => filterRoutesForSession(getRoutesForDateWarehouse(selectedDate, driverSubTab)),
    [getRoutesForDateWarehouse, filterRoutesForSession, selectedDate, driverSubTab]
  );
  const driverComputedList = useMemo(() => {
    const whCfg = warehouseConfigs[driverSubTab];
    return driverRoutes.map((route) => ({
      route,
      metrics: computeRouteMetrics(route, whCfg, driverSubTab)
    }));
  }, [driverRoutes, warehouseConfigs, driverSubTab]);
  const activeDriverItem =
    driverComputedList.find((x) => x.route.id === driverRouteId) || driverComputedList[0] || null;

  // 查詢區結果運算（支援不限區間與日別：日／月彙整；倉別登入者僅能查自己的車）
  const buildQueryRows = useCallback(
    (criteria) => {
      const { startDate, endDate, granularity, distributor } = criteria;
      const vehicleType = isAdmin ? criteria.vehicleType : session?.vehicleType || '全選';
      const warehouse = isAdmin ? criteria.warehouse : session?.warehouse || '全選';

      // 收集日期清單：包含 dailyRecords 已儲存日期 + 若起迄區間合理則展開每日（上限保護避免極端百年區間卡頓，同時保留已存任何歷史日期）
      const dateSet = new Set();
      Object.keys(dailyRecords || {}).forEach((d) => {
        if ((!startDate || d >= startDate) && (!endDate || d <= endDate)) {
          dateSet.add(d);
        }
      });
      if ((!startDate || selectedDate >= startDate) && (!endDate || selectedDate <= endDate)) {
        dateSet.add(selectedDate);
      }
      if (startDate && endDate && startDate <= endDate) {
        let cursor = startDate;
        let safetyCount = 0;
        while (cursor <= endDate && safetyCount < 735) {
          if (dailyRecords[cursor] || cursor === selectedDate || cursor === todayStr) {
            dateSet.add(cursor);
          }
          cursor = addDaysToDateStr(cursor, 1);
          safetyCount += 1;
        }
        // 若區間內完全無紀錄，至少帶入結束日或今日預設檢視
        if (dateSet.size === 0) {
          dateSet.add(endDate);
        }
      }

      const sortedDates = Array.from(dateSet).sort();
      const targetWarehouses = warehouse === '全選' ? WAREHOUSES : [warehouse];
      const dailyFlatRows = [];

      sortedDates.forEach((dStr) => {
        targetWarehouses.forEach((wh) => {
          // 若該日期尚未在 dailyRecords 內，僅針對正光或已設定車輛倉別產生檢視列
          const hasSaved = Boolean(dailyRecords?.[dStr]?.[wh]);
          const whCfg = warehouseConfigs[wh];
          const hasConfiguredVehicles =
            wh === '正光' ||
            (whCfg?.normalVehicles || []).some(isVehicleConfigured) ||
            (whCfg?.gdpVehicles || []).some(isVehicleConfigured);

          if (!hasSaved && !hasConfiguredVehicles) return;

          const rList = filterRoutesForSession(getRoutesForDateWarehouse(dStr, wh));
          rList.forEach((r) => {
            if (vehicleType !== '全選' && r.vehicleType !== vehicleType) return;
            if (distributor !== '全選' && r.distributor !== distributor) return;
            const m = computeRouteMetrics(r, whCfg, wh);
            dailyFlatRows.push({
              id: `${dStr}_${wh}_${r.id}`,
              periodLabel: formatSlashDate(dStr),
              receiveLabel: formatSlashDate(r.receiveDate || dStr),
              monthKey: dStr.slice(0, 7).replace('-', '/'),
              dateStr: dStr,
              warehouse: wh,
              routeNo: r.routeNo,
              vehicleType: r.vehicleType,
              plate: m.vehicleMeta?.plate || '-',
              driver: m.vehicleMeta?.driver || '-',
              distributor: r.distributor || '-',
              capacity: m.capacity,
              actualBoxes: m.actualBoxes,
              loadRateStr: m.loadRateStr,
              firstStoreTime: m.firstStoreTime || '--:--',
              lastStoreTime: m.lastStoreTime || '--:--',
              workDurationMin: m.workDurationMin,
              workDurationStr: m.workDurationStr,
              totalDurationMin: m.totalDurationMin,
              totalDurationStr: m.totalDurationStr,
              freight: m.freight,
              isOverload: m.isOverload
            });
          });
        });
      });

      if (granularity === '日') {
        return dailyFlatRows;
      }

      // 日別 = 「月」彙整
      const groupedMap = new Map();
      dailyFlatRows.forEach((row) => {
        const key = `${row.monthKey}__${row.warehouse}__${row.vehicleType}__${row.distributor}`;
        if (!groupedMap.has(key)) {
          groupedMap.set(key, {
            id: key,
            periodLabel: `${row.monthKey} (月計)`,
            receiveLabel: `${row.monthKey} (月計)`,
            warehouse: row.warehouse,
            routeNo: '彙整',
            vehicleType: row.vehicleType,
            plateSet: new Set(),
            driverSet: new Set(),
            distributor: row.distributor,
            tripCount: 0,
            capacity: 0,
            actualBoxes: 0,
            firstStoreTime: '-',
            lastStoreTime: '-',
            workDurationMin: 0,
            totalDurationMin: 0,
            freight: 0,
            isOverload: false
          });
        }
        const g = groupedMap.get(key);
        g.tripCount += 1;
        if (row.plate !== '-') g.plateSet.add(row.plate);
        if (row.driver !== '-') g.driverSet.add(row.driver);
        g.capacity += row.capacity;
        g.actualBoxes += row.actualBoxes;
        g.workDurationMin += row.workDurationMin;
        g.totalDurationMin += row.totalDurationMin;
        g.freight += row.freight;
        if (row.isOverload) g.isOverload = true;
      });

      return Array.from(groupedMap.values()).map((g) => ({
        ...g,
        plate: g.plateSet.size === 0 ? '-' : g.plateSet.size === 1 ? [...g.plateSet][0] : `${g.plateSet.size}輛車`,
        driver: g.driverSet.size === 0 ? '-' : g.driverSet.size === 1 ? [...g.driverSet][0] : `${g.driverSet.size}位`,
        routeNo: `共 ${g.tripCount} 趟`,
        loadRateStr: g.capacity > 0 ? `${((g.actualBoxes / g.capacity) * 100).toFixed(1)}%` : '0.0%',
        workDurationStr: formatMinutesToHHMM(g.workDurationMin),
        totalDurationStr: formatMinutesToHHMM(g.totalDurationMin)
      }));
    },
    [
      isAdmin,
      session,
      dailyRecords,
      selectedDate,
      todayStr,
      warehouseConfigs,
      getRoutesForDateWarehouse,
      filterRoutesForSession
    ]
  );

  const queryResultRows = useMemo(
    () =>
      buildQueryRows(
        appliedQuery || {
          startDate: queryStartDate,
          endDate: queryEndDate,
          granularity: queryGranularity,
          vehicleType: queryVehicleType,
          warehouse: queryWarehouse,
          distributor: queryDistributor
        }
      ),
    [
      buildQueryRows,
      appliedQuery,
      queryStartDate,
      queryEndDate,
      queryGranularity,
      queryVehicleType,
      queryWarehouse,
      queryDistributor
    ]
  );

  // 運務士（非管理者）只能使用「運務士專區」
  useEffect(() => {
    if (session && session.role !== 'admin' && activeMainTab !== 'driver') {
      setActiveMainTab('driver');
    }
  }, [session, activeMainTab]);

  /** 查詢區：依條件查詢照片與簽名（雲端或本機） */
  const runMediaQuery = useCallback(
    async (criteria) => {
      if (!session) return;
      setMediaQuery((m) => ({ ...m, loading: true }));
      try {
        const { startDate, endDate } = criteria;
        const warehouse = isAdmin ? criteria.warehouse : session.warehouse;
        const vehicleType = isAdmin ? criteria.vehicleType : session.vehicleType;
        let photos = [];
        let signatures = [];
        let capped = false;

        if (
          cloudModeRef.current === 'cloud' &&
          firestoreRef.current &&
          authUserRef.current
        ) {
          const db = firestoreRef.current;
          const fetchKind = async (name) => {
            const cons = [];
            if (startDate) cons.push(where('dateStr', '>=', startDate));
            if (endDate) cons.push(where('dateStr', '<=', endDate));
            cons.push(orderBy('dateStr', 'desc'), limit(200));
            const qs = await getDocs(
              query(
                collection(db, 'artifacts', appIdRef.current, 'public', 'data', name),
                ...cons
              )
            );
            if (qs.size >= 200) capped = true;
            return qs.docs.map((d) => d.data());
          };
          [photos, signatures] = await Promise.all([
            fetchKind(MEDIA_COLLECTIONS.photos),
            fetchKind(MEDIA_COLLECTIONS.signatures)
          ]);
        } else {
          [photos, signatures] = await Promise.all([
            localMediaStore.all('photos'),
            localMediaStore.all('signatures')
          ]);
        }

        const keep = (x) =>
          (!startDate || x.dateStr >= startDate) &&
          (!endDate || x.dateStr <= endDate) &&
          (warehouse === '全選' || x.warehouse === warehouse) &&
          (vehicleType === '全選' || x.vehicleType === vehicleType) &&
          (isAdmin || x.vehicleIndex === session.vehicleIndex);
        const sorter = (a, b) =>
          String(b.dateStr).localeCompare(String(a.dateStr)) ||
          (b.createdAt || b.signedAt || 0) - (a.createdAt || a.signedAt || 0);

        setMediaQuery({
          loading: false,
          photos: photos.filter(keep).sort(sorter),
          signatures: signatures.filter(keep).sort(sorter),
          capped
        });
      } catch (err) {
        console.error('Media query error:', err);
        setMediaQuery((m) => ({ ...m, loading: false }));
      }
    },
    [session, isAdmin]
  );

  // 進入查詢區（或雲端就緒）時自動載入一次照片與簽名
  useEffect(() => {
    if (!isLoggedIn || activeMainTab !== 'query' || mediaMode === 'pending') return;
    runMediaQuery(
      appliedQuery || {
        startDate: queryStartDate,
        endDate: queryEndDate,
        granularity: queryGranularity,
        vehicleType: queryVehicleType,
        warehouse: queryWarehouse,
        distributor: queryDistributor
      }
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isLoggedIn, activeMainTab, mediaMode]);

  // 運務士專區：載入／即時監聽「所選日期」的照片與簽名
  useEffect(() => {
    if (!isLoggedIn || activeMainTab !== 'driver' || mediaMode === 'pending') return undefined;
    if (mediaMode === 'local') {
      let cancelled = false;
      (async () => {
        const [p, s] = await Promise.all([
          localMediaStore.all('photos'),
          localMediaStore.all('signatures')
        ]);
        if (cancelled) return;
        setMediaPhotos(p.filter((x) => x.dateStr === selectedDate));
        setMediaSignatures(s.filter((x) => x.dateStr === selectedDate));
      })();
      return () => {
        cancelled = true;
      };
    }
    const db = firestoreRef.current;
    if (!db) return undefined;
    const listen = (name, setter) =>
      onSnapshot(
        query(
          collection(db, 'artifacts', appIdRef.current, 'public', 'data', name),
          where('dateStr', '==', selectedDate)
        ),
        (qs) => setter(qs.docs.map((d) => d.data())),
        (err) => console.error('Media snapshot error:', err)
      );
    const u1 = listen(MEDIA_COLLECTIONS.photos, setMediaPhotos);
    const u2 = listen(MEDIA_COLLECTIONS.signatures, setMediaSignatures);
    return () => {
      u1();
      u2();
    };
  }, [isLoggedIn, activeMainTab, mediaMode, selectedDate, mediaTick]);

  const mediaPut = async (kind, item) => {
    if (cloudModeRef.current === 'cloud' && firestoreRef.current && authUserRef.current) {
      const ref = doc(
        firestoreRef.current,
        'artifacts',
        appIdRef.current,
        'public',
        'data',
        MEDIA_COLLECTIONS[kind],
        item.id
      );
      // 離線時寫入會排隊，最多等 20 秒就先回到畫面（連線後自動補傳）
      await Promise.race([setDoc(ref, item), new Promise((resolve) => setTimeout(resolve, 20000))]);
    } else {
      await localMediaStore.put(kind, item);
      setMediaTick((n) => n + 1);
    }
  };

  const mediaRemove = async (kind, id) => {
    if (cloudModeRef.current === 'cloud' && firestoreRef.current && authUserRef.current) {
      await deleteDoc(
        doc(
          firestoreRef.current,
          'artifacts',
          appIdRef.current,
          'public',
          'data',
          MEDIA_COLLECTIONS[kind],
          id
        )
      );
    } else {
      await localMediaStore.remove(kind, id);
      setMediaTick((n) => n + 1);
    }
  };

  /** 刪除採「點兩下確認」，不使用瀏覽器跳窗 */
  const armDelete = (key, action) => {
    if (armedDeleteKey === key) {
      if (armTimerRef.current) clearTimeout(armTimerRef.current);
      setArmedDeleteKey('');
      action();
      return;
    }
    setArmedDeleteKey(key);
    if (armTimerRef.current) clearTimeout(armTimerRef.current);
    armTimerRef.current = setTimeout(() => setArmedDeleteKey(''), 3000);
  };

  const buildMediaBase = (ctx) => ({
    dateStr: selectedDate,
    warehouse: ctx.wh,
    routeId: ctx.route.id,
    routeNo: ctx.route.routeNo,
    vehicleType: ctx.route.vehicleType,
    vehicleIndex: Number.isInteger(ctx.route.vehicleIndex) ? ctx.route.vehicleIndex : 0,
    plate: ctx.metrics.vehicleMeta?.plate || '',
    driver: ctx.metrics.vehicleMeta?.driver || '',
    by: session?.label || ''
  });

  /** 拍照／多選照片上傳：自動縮小後同步雲端 */
  const handleUploadFiles = async (files, ctx, store = null) => {
    const list = Array.from(files || []).filter((f) => f.type.startsWith('image/'));
    if (list.length === 0) return;
    let done = 0;
    let failed = 0;
    for (const file of list) {
      setUploadBusy(`上傳中 ${done + 1} / ${list.length}（自動縮小畫素）…`);
      try {
        const img = await compressImageFile(file);
        await mediaPut('photos', {
          ...buildMediaBase(ctx),
          id: `ph_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
          storeId: store ? store.id : '',
          storeName: store ? store.name || '' : '',
          dataUrl: img.dataUrl,
          width: img.width,
          height: img.height,
          bytes: img.bytes,
          createdAt: Date.now()
        });
        done += 1;
      } catch (err) {
        console.error('Photo upload failed:', err);
        failed += 1;
      }
    }
    setUploadBusy('');
    showToast(
      failed > 0 ? `已上傳 ${done} 張，${failed} 張失敗` : `已上傳 ${done} 張照片並同步雲端`,
      failed > 0 ? 'info' : 'success'
    );
  };

  const handleSaveSignature = async (dataUrl, signerName) => {
    if (!signTarget) return;
    const { store } = signTarget;
    try {
      await mediaPut('signatures', {
        ...buildMediaBase(signTarget),
        id: signatureDocId(selectedDate, signTarget.wh, signTarget.route.id, store.id),
        storeId: store.id,
        storeName: store.name || '',
        signerName: signerName || '',
        dataUrl,
        signedAt: Date.now()
      });
      showToast(`已儲存「${store.name || '門市'}」簽名`, 'success');
    } catch (err) {
      console.error('Signature save failed:', err);
      showToast('簽名儲存失敗，請重試', 'info');
    }
    setSignTarget(null);
  };

  const downloadAllMedia = (items, kind) => {
    items.forEach((it, idx) => {
      setTimeout(() => {
        if (kind === 'photos') {
          downloadDataUrl(it.dataUrl, photoFileName(it, idx));
        } else {
          downloadDataUrl(it.dataUrl, `${it.dateStr}_${it.warehouse}_${it.storeName || '門市'}_簽名.png`);
        }
      }, idx * 350);
    });
  };

  const handleRunQuery = () => {
    const criteria = {
      startDate: queryStartDate,
      endDate: queryEndDate,
      granularity: queryGranularity,
      vehicleType: queryVehicleType,
      warehouse: queryWarehouse,
      distributor: queryDistributor
    };
    setAppliedQuery(criteria);
    // 直接以最新條件計算筆數，避免顯示上一次查詢的舊筆數
    showToast(`查詢完成，共 ${buildQueryRows(criteria).length} 筆資料`, 'success');
    runMediaQuery(criteria);
  };

  /** 下載 EXCEL 報表（HTML Table .xls 格式，含 UTF-8 BOM 完美支援中文與數值對齊） */
  const handleDownloadExcel = () => {
    const activeCriteria = appliedQuery || {
      startDate: queryStartDate,
      endDate: queryEndDate,
      granularity: queryGranularity,
      vehicleType: queryVehicleType,
      warehouse: queryWarehouse,
      distributor: queryDistributor
    };

    const totalCap = queryResultRows.reduce((s, r) => s + r.capacity, 0);
    const totalAct = queryResultRows.reduce((s, r) => s + r.actualBoxes, 0);
    const totalWorkMin = queryResultRows.reduce((s, r) => s + r.workDurationMin, 0);
    const totalAllMin = queryResultRows.reduce((s, r) => s + r.totalDurationMin, 0);
    const totalFreight = queryResultRows.reduce((s, r) => s + r.freight, 0);
    const avgRate = totalCap > 0 ? `${((totalAct / totalCap) * 100).toFixed(1)}%` : '0.0%';

    const escapeHtml = (val) =>
      String(val ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;');

    const tableRowsHtml = queryResultRows
      .map(
        (r) => `
        <tr>
          <td style="mso-number-format:'\\@';">${escapeHtml(r.periodLabel)}</td>
          <td style="mso-number-format:'\\@';">${escapeHtml(r.receiveLabel)}</td>
          <td>${escapeHtml(r.warehouse)}</td>
          <td>${escapeHtml(r.routeNo)}</td>
          <td>${escapeHtml(r.vehicleType)}</td>
          <td>${escapeHtml(r.plate)}</td>
          <td>${escapeHtml(r.driver)}</td>
          <td>${escapeHtml(r.distributor)}</td>
          <td>${r.capacity}</td>
          <td>${r.actualBoxes}</td>
          <td>${escapeHtml(r.loadRateStr)}</td>
          <td style="mso-number-format:'\\@';">${escapeHtml(r.firstStoreTime)}</td>
          <td style="mso-number-format:'\\@';">${escapeHtml(r.lastStoreTime)}</td>
          <td style="mso-number-format:'\\@';">${escapeHtml(r.workDurationStr)}</td>
          <td style="mso-number-format:'\\@';">${escapeHtml(r.totalDurationStr)}</td>
          <td>${r.freight}</td>
        </tr>`
      )
      .join('');

    const htmlDoc = `
      <html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:x="urn:schemas-microsoft-com:office:excel" xmlns="http://www.w3.org/TR/REC-html40">
      <head>
        <meta charset="UTF-8" />
        <style>
          table { border-collapse: collapse; font-family: "Microsoft JhengHei", sans-serif; font-size: 12px; }
          th { background-color: #1e293b; color: #ffffff; font-weight: bold; border: 1px solid #94a3b8; padding: 6px 10px; }
          td { border: 1px solid #cbd5e1; padding: 5px 10px; text-align: center; }
          .summary-row td { background-color: #f1f5f9; font-weight: bold; }
        </style>
      </head>
      <body>
        <h3>醫藥配送彙整查詢報表（日別：${escapeHtml(activeCriteria.granularity)}｜區間：${escapeHtml(
      formatSlashDate(activeCriteria.startDate)
    )} ~ ${escapeHtml(formatSlashDate(activeCriteria.endDate))}）</h3>
        <table>
          <thead>
            <tr>
              <th>配送日</th>
              <th>進貨日</th>
              <th>倉別</th>
              <th>路線</th>
              <th>車型</th>
              <th>車牌</th>
              <th>運務士</th>
              <th>配送商</th>
              <th>車型箱數</th>
              <th>實際箱數</th>
              <th>裝載率</th>
              <th>首店時間</th>
              <th>末店時間</th>
              <th>作業工時</th>
              <th>合計工時</th>
              <th>運費(元)</th>
            </tr>
          </thead>
          <tbody>
            ${tableRowsHtml}
            <tr class="summary-row">
              <td colspan="8">查詢總計（共 ${queryResultRows.length} 筆）</td>
              <td>${totalCap}</td>
              <td>${totalAct}</td>
              <td>${avgRate}</td>
              <td>-</td>
              <td>-</td>
              <td style="mso-number-format:'\\@';">${formatMinutesToHHMM(totalWorkMin)}</td>
              <td style="mso-number-format:'\\@';">${formatMinutesToHHMM(totalAllMin)}</td>
              <td>${totalFreight}</td>
            </tr>
          </tbody>
        </table>
      </body>
      </html>
    `;

    const blob = new Blob(['\uFEFF' + htmlDoc], {
      type: 'application/vnd.ms-excel;charset=utf-8;'
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `醫藥配送彙整報表_${activeCriteria.startDate || 'all'}_${
      activeCriteria.endDate || 'all'
    }.xls`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    showToast('已下載 EXCEL 報表檔案！', 'success');
  };

  const handleCopyConnectionId = () => {
    if (!connectionId) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(connectionId).catch(() => {});
    }
    setCopiedId(true);
    setTimeout(() => setCopiedId(false), 1800);
  };

  const selectedWeekday = getWeekdayInfo(selectedDate);
  const currentModalCfg =
    draftConfigs[settingsModalTab] || createBlankWarehouseConfig();

  // ==========================================
  // 畫面渲染
  // ==========================================

  // 查詢區照片／簽名：可依門市店名篩選
  const mediaStoreOptions = Array.from(
    new Set(
      [...mediaQuery.photos, ...mediaQuery.signatures]
        .map((x) => x.storeName)
        .filter(Boolean)
    )
  ).sort();
  const shownMediaPhotos = mediaQuery.photos.filter(
    (p) => !mediaStoreFilter || (p.storeName || '') === mediaStoreFilter
  );
  const shownMediaSigs = mediaQuery.signatures.filter(
    (s) => !mediaStoreFilter || (s.storeName || '') === mediaStoreFilter
  );

  // ------------------------------------------------------------------
  // 運務士專區：單一路線三大區塊（①時間箱數登錄 ②拍照上傳 ③門市簽名）
  // ------------------------------------------------------------------
  const renderDriverRoute = ({ route, metrics }) => {
    const wh = driverSubTab;
    const isN = metrics.isNormal;
    const ctx = { wh, route, metrics };
    const photos = mediaPhotos
      .filter((p) => p.routeId === route.id && p.warehouse === wh)
      .sort((a, b) => (a.createdAt || 0) - (b.createdAt || 0));
    const sigs = mediaSignatures.filter((s) => s.routeId === route.id && s.warehouse === wh);
    const sigByStore = new Map(sigs.map((s) => [s.storeId, s]));
    const storeIds = new Set((metrics.computedStores || []).map((s) => s.id));
    const orphanSigs = sigs.filter((s) => !storeIds.has(s.storeId));

    const timeField = (field, label, hint) => (
      <div>
        <label className="block text-sm font-extrabold text-slate-700 mb-1.5 text-center">
          {label}
        </label>
        <input
          type="text"
          inputMode="numeric"
          placeholder="例 0830"
          value={route[field] ?? ''}
          onChange={(e) =>
            updateRouteField(selectedDate, wh, route.id, field, e.target.value)
          }
          onBlur={(e) =>
            updateRouteField(selectedDate, wh, route.id, field, normalizeTimeInput(e.target.value))
          }
          className="w-full h-14 text-center text-2xl font-mono font-bold rounded-xl border-2 border-slate-300 bg-white focus:outline-none focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
        />
        {hint && <div className="mt-1 text-xs text-center font-mono text-teal-700">{hint}</div>}
      </div>
    );

    const numField = (st, sIdx, key, label, tone = 'slate') => (
      <div>
        <label
          className={`block text-xs font-extrabold mb-1 text-center ${
            tone === 'orange' ? 'text-orange-700' : 'text-slate-600'
          }`}
        >
          {label}
        </label>
        <input
          type="number"
          inputMode="numeric"
          min="0"
          placeholder="0"
          data-route-id={route.id}
          data-row-idx={sIdx}
          data-col-key={key}
          value={st[key] ?? ''}
          onChange={(e) => updateStoreField(selectedDate, wh, route.id, st.id, key, e.target.value)}
          onKeyDown={(e) => handleStoreCellKeyDown(e, route.id, sIdx, key, st, wh)}
          className={`w-full h-14 text-center text-xl font-mono font-bold rounded-xl border-2 focus:outline-none focus:ring-4 ${
            tone === 'orange'
              ? 'border-orange-300 bg-orange-50 focus:border-orange-500 focus:ring-orange-100'
              : 'border-slate-300 bg-white focus:border-teal-500 focus:ring-teal-100'
          }`}
        />
      </div>
    );

    return (
      <div className="space-y-5">
        {/* ① 時間與箱數登錄 */}
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div
            className={`px-4 sm:px-6 py-3.5 text-white flex flex-wrap items-center gap-x-4 gap-y-2 ${
              isN ? 'bg-amber-600' : 'bg-sky-700'
            }`}
          >
            <span className="text-base sm:text-lg font-extrabold">① 時間與箱數登錄</span>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white/20 text-sm font-bold">
              {isN ? <Truck className="w-4 h-4" /> : <Snowflake className="w-4 h-4" />}
              {route.vehicleType}
              {metrics.vehicleMeta?.plate
                ? `（${metrics.vehicleMeta.plate}・${metrics.vehicleMeta.driver || ''}）`
                : ''}
            </span>
            <span className="text-sm font-semibold">路線 {route.routeNo}</span>
            <span className="text-sm font-semibold">配送商：{route.distributor || '-'}</span>
            <span className="text-sm font-mono font-bold ml-auto">
              實際 {metrics.actualBoxes} / {metrics.capacity} 箱（{metrics.loadRateStr}）
            </span>
          </div>

          <div className="p-4 sm:p-6 space-y-5">
            <div>
              <div className="text-sm font-extrabold text-slate-700 mb-2">
                行車時間（輸入 4 碼數字，如 0830 會自動轉為 08:30）
              </div>
              <div
                className={`grid gap-3 ${
                  isN ? 'grid-cols-2 sm:grid-cols-3' : 'grid-cols-2 sm:grid-cols-3 lg:grid-cols-5'
                } p-3 rounded-2xl ${isN ? 'bg-amber-50/60' : 'bg-sky-50/60'}`}
              >
                {timeField('departTime', '出發時間')}
                {!isN && timeField('arriveXiushui', '至秀水', `至秀水工時 ${metrics.toXiushuiStr}`)}
                {!isN && timeField('departXiushui', '秀水出發')}
                {timeField(
                  'arriveFirstStore',
                  '至第一店時間',
                  isN
                    ? `至第一店工時 ${metrics.toFirstStoreStr}`
                    : `秀水至第一店 ${metrics.xiushuiToFirstStr}`
                )}
                {timeField('returnDaduTime', '返回大肚倉', `返倉工時 ${metrics.returnDaduStr}`)}
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                <div className="text-sm font-extrabold text-slate-700">
                  藥局門市到店時間與箱數（合計 ＝ 箱數＋外露＋調撥＋其他；
                  <span className="text-orange-700">回收不計入合計</span>）
                </div>
                <div className="text-sm font-mono font-extrabold text-teal-800 bg-teal-50 border border-teal-200 rounded-lg px-3 py-1">
                  合計 {metrics.storesTotalBoxes} 箱｜回收 {metrics.sumRecycle} 箱
                </div>
              </div>

              <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
                {metrics.computedStores.map((st, sIdx) => (
                  <div
                    key={st.id}
                    className="rounded-2xl border-2 border-slate-200 bg-slate-50/50 p-3 space-y-3"
                  >
                    <div className="flex items-center gap-2">
                      <span className="w-9 h-9 shrink-0 rounded-full bg-slate-800 text-white text-sm font-extrabold flex items-center justify-center">
                        {sIdx + 1}
                      </span>
                      <input
                        type="text"
                        placeholder="藥局店名"
                        data-route-id={route.id}
                        data-row-idx={sIdx}
                        data-col-key="name"
                        value={st.name}
                        onChange={(e) =>
                          updateStoreField(selectedDate, wh, route.id, st.id, 'name', e.target.value)
                        }
                        onKeyDown={(e) => handleStoreCellKeyDown(e, route.id, sIdx, 'name', st, wh)}
                        className="flex-1 min-w-0 h-12 px-3 text-lg font-extrabold text-slate-900 rounded-xl border-2 border-slate-300 bg-white focus:outline-none focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
                      />
                      {sigByStore.has(st.id) && (
                        <span className="shrink-0 text-[11px] font-extrabold px-2 py-1 rounded-lg bg-emerald-100 text-emerald-700">
                          已簽名
                        </span>
                      )}
                      <button
                        type="button"
                        onClick={() => removeStoreRowFromRoute(selectedDate, wh, route.id, st.id)}
                        className="shrink-0 p-2 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                        title="刪除此門市"
                      >
                        <Trash2 className="w-5 h-5" />
                      </button>
                    </div>

                    <div className="grid grid-cols-3 gap-2">
                      <div className="col-span-2">
                        <label className="block text-xs font-extrabold mb-1 text-center text-slate-600">
                          到店時間
                        </label>
                        <input
                          type="text"
                          inputMode="numeric"
                          placeholder="例 0830"
                          data-route-id={route.id}
                          data-row-idx={sIdx}
                          data-col-key="arriveTime"
                          value={st.arriveTime}
                          onChange={(e) =>
                            updateStoreField(
                              selectedDate,
                              wh,
                              route.id,
                              st.id,
                              'arriveTime',
                              e.target.value
                            )
                          }
                          onBlur={(e) =>
                            updateStoreField(
                              selectedDate,
                              wh,
                              route.id,
                              st.id,
                              'arriveTime',
                              normalizeTimeInput(e.target.value)
                            )
                          }
                          onKeyDown={(e) =>
                            handleStoreCellKeyDown(e, route.id, sIdx, 'arriveTime', st, wh)
                          }
                          className="w-full h-14 text-center text-2xl font-mono font-bold rounded-xl border-2 border-slate-300 bg-white focus:outline-none focus:border-teal-500 focus:ring-4 focus:ring-teal-100"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-extrabold mb-1 text-center text-teal-700">
                          合計箱數
                        </label>
                        <div className="h-14 flex items-center justify-center rounded-xl bg-teal-100 text-teal-800 text-2xl font-mono font-extrabold">
                          {st.rowTotal}
                        </div>
                      </div>
                    </div>

                    <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">
                      {numField(st, sIdx, 'boxes', '箱數')}
                      {numField(st, sIdx, 'exposedBoxes', '外露箱數')}
                      {numField(st, sIdx, 'transferBoxes', '調撥箱數')}
                      {numField(st, sIdx, 'otherBoxes', '其他')}
                      {numField(st, sIdx, 'recycleBoxes', '回收', 'orange')}
                    </div>
                  </div>
                ))}
              </div>

              <button
                type="button"
                onClick={() => addStoreRowToRoute(selectedDate, wh, route.id)}
                className="mt-3 w-full sm:w-auto h-12 px-5 inline-flex items-center justify-center gap-2 rounded-xl border-2 border-dashed border-slate-400 bg-white text-slate-700 text-base font-extrabold hover:bg-slate-50"
              >
                <Plus className="w-5 h-5 text-teal-600" />
                <span>新增藥局店名</span>
              </button>
            </div>
          </div>
        </div>

        {/* ② 拍照上傳（依門市對應） */}
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-4 sm:px-6 py-3.5 bg-slate-800 text-white flex items-center justify-between gap-3">
            <span className="text-base sm:text-lg font-extrabold">② 拍照上傳（請選擇對應門市）</span>
            <span className="text-sm font-mono">已上傳 {photos.length} 張</span>
          </div>
          <div className="p-4 sm:p-6 space-y-4">
            <input
              ref={cameraInputRef}
              type="file"
              accept="image/*"
              capture="environment"
              className="hidden"
              onChange={(e) => {
                const files = Array.from(e.target.files || []);
                e.target.value = '';
                handleUploadFiles(files, ctx, photoTargetRef.current);
              }}
            />
            <input
              ref={galleryInputRef}
              type="file"
              accept="image/*"
              multiple
              className="hidden"
              onChange={(e) => {
                const files = Array.from(e.target.files || []);
                e.target.value = '';
                handleUploadFiles(files, ctx, photoTargetRef.current);
              }}
            />
            <p className="text-xs text-slate-500">
              每間門市各有自己的拍照按鈕，照片會記錄店名；自動縮小畫素（最長邊 1280 像素）並同步雲端，可在「查詢區」依店名查詢與下載。
            </p>
            {uploadBusy && (
              <div className="px-4 py-2.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 text-sm font-bold">
                {uploadBusy}
              </div>
            )}

            {metrics.computedStores.length === 0 && (
              <div className="py-6 text-center text-sm text-slate-400 border border-dashed border-slate-300 rounded-xl">
                請先在上方新增藥局店名
              </div>
            )}

            {[
              ...metrics.computedStores.map((st, sIdx) => ({
                key: st.id,
                store: st,
                title: `${sIdx + 1}. ${st.name || '（未填店名）'}`,
                items: photos.filter((p) => p.storeId === st.id)
              })),
              {
                key: '__other__',
                store: null,
                title: '其他（未對應門市）',
                items: photos.filter((p) => !storeIds.has(p.storeId))
              }
            ]
              .filter((g) => g.store || g.items.length > 0)
              .map((g) => (
                <div key={g.key} className="rounded-2xl border-2 border-slate-200 p-3 space-y-3">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <div className="flex-1 min-w-[140px]">
                      <div className="text-lg font-extrabold text-slate-900">{g.title}</div>
                      <div className="text-xs text-slate-500">已上傳 {g.items.length} 張</div>
                    </div>
                    <button
                      type="button"
                      disabled={Boolean(uploadBusy)}
                      onClick={() => {
                        photoTargetRef.current = g.store;
                        cameraInputRef.current && cameraInputRef.current.click();
                      }}
                      className="h-12 px-4 inline-flex items-center gap-1.5 rounded-xl bg-teal-600 hover:bg-teal-700 disabled:bg-slate-300 text-white text-base font-extrabold"
                    >
                      <Camera className="w-5 h-5" />
                      <span>拍照上傳</span>
                    </button>
                    <button
                      type="button"
                      disabled={Boolean(uploadBusy)}
                      onClick={() => {
                        photoTargetRef.current = g.store;
                        galleryInputRef.current && galleryInputRef.current.click();
                      }}
                      className="h-12 px-4 inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:bg-slate-300 text-white text-base font-extrabold"
                    >
                      <ImagePlus className="w-5 h-5" />
                      <span>選擇照片（可多選）</span>
                    </button>
                  </div>

                  {g.items.length > 0 && (
                    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
                      {g.items.map((p) => (
                        <div
                          key={p.id}
                          className="relative rounded-xl overflow-hidden border border-slate-200 bg-slate-100"
                        >
                          <button
                            type="button"
                            onClick={() =>
                              setViewPhoto({
                                dataUrl: p.dataUrl,
                                label: `${formatSlashDate(p.dateStr)} ${p.warehouse} ${p.storeName || '未指定門市'} ${formatClock(p.createdAt)}`,
                                fileName: photoFileName(p)
                              })
                            }
                            className="block w-full"
                          >
                            <img src={p.dataUrl} alt="配送照片" className="w-full h-32 object-cover" />
                          </button>
                          <div className="flex items-center justify-between px-2 py-1.5 bg-white text-[11px] text-slate-600">
                            <span className="font-mono">{formatClock(p.createdAt)}</span>
                            <button
                              type="button"
                              onClick={() => armDelete(`ph_${p.id}`, () => mediaRemove('photos', p.id))}
                              className={`px-2 py-0.5 rounded font-bold ${
                                armedDeleteKey === `ph_${p.id}`
                                  ? 'bg-rose-600 text-white'
                                  : 'text-rose-600 hover:bg-rose-50'
                              }`}
                            >
                              {armedDeleteKey === `ph_${p.id}` ? '確定刪除？' : '刪除'}
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
          </div>
        </div>

        {/* ③ 門市人員線上簽名 */}
        <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-4 sm:px-6 py-3.5 bg-slate-800 text-white flex items-center justify-between gap-3">
            <span className="text-base sm:text-lg font-extrabold">③ 門市人員簽名</span>
            <span className="text-sm font-mono">
              已簽 {sigs.length} / {metrics.computedStores.length} 間
            </span>
          </div>
          <div className="p-4 sm:p-6 space-y-3">
            <p className="text-xs text-slate-500">
              請到店後交給門市人員，點「簽名」在畫面上簽名；簽錯可「清除重簽」或刪除後重簽。簽名會同步雲端，可在「查詢區」查詢與下載。
            </p>
            {metrics.computedStores.length === 0 && (
              <div className="py-6 text-center text-sm text-slate-400 border border-dashed border-slate-300 rounded-xl">
                請先在上方新增藥局店名
              </div>
            )}
            {metrics.computedStores.map((st, sIdx) => {
              const sig = sigByStore.get(st.id);
              return (
                <div
                  key={st.id}
                  className="flex flex-wrap items-center gap-3 p-3 rounded-2xl border-2 border-slate-200"
                >
                  <span className="w-9 h-9 shrink-0 rounded-full bg-slate-800 text-white text-sm font-extrabold flex items-center justify-center">
                    {sIdx + 1}
                  </span>
                  <div className="flex-1 min-w-[120px]">
                    <div className="text-lg font-extrabold text-slate-900">
                      {st.name || '（未填店名）'}
                    </div>
                    {sig ? (
                      <div className="text-xs text-emerald-700 font-semibold">
                        已簽名 {formatClock(sig.signedAt)}
                        {sig.signerName ? `・${sig.signerName}` : ''}
                      </div>
                    ) : (
                      <div className="text-xs text-slate-400">尚未簽名</div>
                    )}
                  </div>
                  {sig && (
                    <img
                      src={sig.dataUrl}
                      alt="簽名"
                      className="h-16 w-32 object-contain rounded-lg border border-slate-200 bg-white"
                    />
                  )}
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setSignTarget({ ...ctx, store: st })}
                      className="h-12 px-4 inline-flex items-center gap-1.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-base font-extrabold"
                    >
                      <PenLine className="w-5 h-5" />
                      <span>{sig ? '重簽' : '簽名'}</span>
                    </button>
                    {sig && (
                      <button
                        type="button"
                        onClick={() => armDelete(`sg_${sig.id}`, () => mediaRemove('signatures', sig.id))}
                        className={`h-12 px-3 rounded-xl border-2 text-sm font-extrabold ${
                          armedDeleteKey === `sg_${sig.id}`
                            ? 'bg-rose-600 border-rose-600 text-white'
                            : 'border-rose-200 text-rose-600 bg-rose-50'
                        }`}
                      >
                        {armedDeleteKey === `sg_${sig.id}` ? '確定刪除？' : '刪除'}
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
            {orphanSigs.map((sig) => (
              <div
                key={sig.id}
                className="flex flex-wrap items-center gap-3 p-3 rounded-2xl border border-dashed border-slate-300 bg-slate-50"
              >
                <div className="flex-1 min-w-[120px] text-sm font-bold text-slate-700">
                  {sig.storeName || '（門市）'}
                  <span className="ml-2 text-xs font-normal text-slate-400">
                    此門市已不在列表，簽名仍保留
                  </span>
                </div>
                <img src={sig.dataUrl} alt="簽名" className="h-12 w-24 object-contain rounded border border-slate-200 bg-white" />
                <button
                  type="button"
                  onClick={() => armDelete(`sg_${sig.id}`, () => mediaRemove('signatures', sig.id))}
                  className="h-10 px-3 rounded-lg border border-rose-200 text-rose-600 bg-rose-50 text-xs font-bold"
                >
                  {armedDeleteKey === `sg_${sig.id}` ? '確定刪除？' : '刪除'}
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  };

  // 尚未登入：顯示登入入口
  if (!session) {
    return <LoginScreen onLogin={handleLogin} />;
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800 pt-12 sm:pt-16 pb-16 px-3 sm:px-6">
      {/* 右下角非阻斷提示訊息 Toast */}
      {toast && (
        <div className="fixed bottom-5 right-5 z-50 flex items-center gap-2 px-4 py-3 rounded-xl shadow-lg border bg-slate-900 text-white border-slate-700 text-xs sm:text-sm font-medium">
          <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
          <span>{toast.message}</span>
        </div>
      )}

      <div className="max-w-[1680px] mx-auto space-y-5">
        {/* 頂部導覽區塊（已下移預留安全高度，確保生成網頁後所有按鍵皆可順暢點選） */}
        <header className="bg-white rounded-2xl border border-slate-200/90 shadow-sm px-4 sm:px-6 py-4">
          <div className="flex flex-col xl:flex-row xl:items-center xl:justify-between gap-4">
            {/* 左上角：系統名稱 ＋ 三大分頁「配送彙整表」、「手輸專區」、「查詢區」 */}
            <div className="flex flex-col md:flex-row md:items-center gap-4">
              <div className="flex items-center gap-3 shrink-0">
                <div className="w-10 h-10 rounded-xl bg-teal-600 text-white flex items-center justify-center shadow-sm">
                  <Package className="w-5 h-5" />
                </div>
                <div>
                  <h1 className="text-lg sm:text-xl font-extrabold text-slate-900 tracking-tight">
                    醫藥配送彙整表
                  </h1>
                  <p className="text-xs text-slate-500">
                    大肚倉醫藥物流管理・多人即時協作系統
                  </p>
                </div>
              </div>

              {/* 左上角三大分頁按鈕 */}
              <nav className="inline-flex flex-wrap items-center bg-slate-100 p-1.5 rounded-xl border border-slate-200/80 gap-1">
                <button
                  type="button"
                  onClick={() => handleSwitchMainTab('driver')}
                  className={`flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs sm:text-sm font-bold transition ${
                    activeMainTab === 'driver'
                      ? 'bg-white text-teal-700 shadow-sm border border-teal-100'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <ClipboardList className="w-4 h-4" />
                  <span>運務士專區</span>
                </button>

                {isAdmin && (
                <>
                <button
                  type="button"
                  onClick={() => handleSwitchMainTab('summary')}
                  className={`flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs sm:text-sm font-bold transition ${
                    activeMainTab === 'summary'
                      ? 'bg-white text-teal-700 shadow-sm border border-teal-100'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <FileSpreadsheet className="w-4 h-4" />
                  <span>配送彙整表</span>
                </button>

                <button
                  type="button"
                  onClick={() => handleSwitchMainTab('manual')}
                  className={`flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs sm:text-sm font-bold transition ${
                    activeMainTab === 'manual'
                      ? 'bg-white text-teal-700 shadow-sm border border-teal-100'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <Edit3 className="w-4 h-4" />
                  <span>手輸專區</span>
                </button>

                <button
                  type="button"
                  onClick={() => handleSwitchMainTab('query')}
                  className={`flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs sm:text-sm font-bold transition ${
                    activeMainTab === 'query'
                      ? 'bg-white text-teal-700 shadow-sm border border-teal-100'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <Search className="w-4 h-4" />
                  <span>查詢區</span>
                </button>
                </>
                )}
              </nav>
            </div>

            {/* 右側：多人雲端同步狀態 ＋ 車輛與排程設定按鈕 */}
            <div className="flex flex-wrap items-center gap-2.5">
              <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold">
                <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                <Cloud className="w-3.5 h-3.5 text-emerald-600" />
                <span>{syncStatus}</span>
                <span className="text-emerald-300">|</span>
                <Users className="w-3.5 h-3.5 text-emerald-600" />
                <span>線上 {onlineUsers} 人</span>
              </div>

              <div className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-slate-100 border border-slate-200 text-slate-600 text-xs font-mono">
                <span>連線ID: {connectionId}</span>
                <button
                  type="button"
                  onClick={handleCopyConnectionId}
                  className="p-0.5 rounded hover:bg-slate-200 text-slate-500 hover:text-slate-800 transition"
                  title="複製連線 ID"
                >
                  {copiedId ? (
                    <Check className="w-3.5 h-3.5 text-emerald-600" />
                  ) : (
                    <Copy className="w-3.5 h-3.5" />
                  )}
                </button>
              </div>

              <div className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-indigo-50 border border-indigo-200 text-indigo-800 text-xs font-bold">
                <Lock className="w-3.5 h-3.5 text-indigo-500" />
                <span>{session.label}</span>
              </div>

              {isAdmin && (
                <button
                  type="button"
                  onClick={openSettingsModal}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold shadow-sm transition"
                >
                  <Settings className="w-3.5 h-3.5" />
                  <span>車輛與排程設定</span>
                </button>
              )}

              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-100 text-slate-700 text-xs font-bold transition"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>登出</span>
              </button>
            </div>
          </div>
        </header>

        {/* ============================================================ */}
        {/* 分頁零：運務士專區（運務士／日翊登錄用） */}
        {/* ============================================================ */}
        {activeMainTab === 'driver' && (
          <section className="space-y-5">
            <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-4 sm:p-5 flex flex-wrap items-center justify-between gap-4">
              <div className="flex flex-wrap items-center gap-3">
                <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl bg-teal-50 text-teal-800 border border-teal-200 text-sm font-extrabold">
                  <ClipboardList className="w-4 h-4 text-teal-600" />
                  <span>運務士專區</span>
                </div>
                {allowedWarehouses.length > 1 && (
                  <div className="inline-flex bg-slate-100 p-1 rounded-xl border border-slate-200">
                    {allowedWarehouses.map((wh) => (
                      <button
                        key={wh}
                        type="button"
                        onClick={() => {
                          setDriverSubTab(wh);
                          setDriverRouteId('');
                        }}
                        className={`px-4 py-1.5 rounded-lg text-sm font-bold transition ${
                          driverSubTab === wh
                            ? 'bg-teal-600 text-white shadow-sm'
                            : 'text-slate-600 hover:text-slate-900'
                        }`}
                      >
                        {wh}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                <div className="inline-flex items-center bg-white border border-slate-300 rounded-xl overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setSelectedDate((d) => addDaysToDateStr(d, -1))}
                    className="px-3 py-2 hover:bg-slate-100 text-slate-600 transition"
                  >
                    <ChevronLeft className="w-5 h-5" />
                  </button>
                  <input
                    type="date"
                    value={selectedDate}
                    onChange={(e) => {
                      if (e.target.value) setSelectedDate(e.target.value);
                    }}
                    className="px-2 py-1 text-sm font-mono font-bold text-slate-800 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => setSelectedDate((d) => addDaysToDateStr(d, 1))}
                    className="px-3 py-2 hover:bg-slate-100 text-slate-600 transition"
                  >
                    <ChevronRight className="w-5 h-5" />
                  </button>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedDate(todayStr)}
                  className="px-3 py-2 rounded-xl bg-teal-50 hover:bg-teal-100 border border-teal-200 text-teal-800 text-xs font-bold"
                >
                  今日
                </button>
                <span className="text-xs font-bold text-indigo-700 bg-indigo-50 border border-indigo-200 px-3 py-2 rounded-xl">
                  配送日＝進貨日：{formatSlashDate(selectedDate)} ({selectedWeekday.label})
                </span>
              </div>
            </div>

            {driverComputedList.length === 0 ? (
              <div className="bg-white rounded-2xl border border-dashed border-slate-300 p-8 text-center text-slate-400 text-sm">
                {isAdmin
                  ? '當日預設不出車（尚無配送路線），如臨時出車請至「配送彙整表」新增路線'
                  : '當日尚無您的配送路線'}
              </div>
            ) : (
              <>
                {driverComputedList.length > 1 && (
                  <div className="flex flex-wrap items-center gap-2">
                    {driverComputedList.map(({ route, metrics }) => (
                      <button
                        key={route.id}
                        type="button"
                        onClick={() => setDriverRouteId(route.id)}
                        className={`px-4 py-2.5 rounded-xl text-sm font-extrabold border-2 transition ${
                          activeDriverItem && activeDriverItem.route.id === route.id
                            ? metrics.isNormal
                              ? 'bg-amber-500 text-white border-amber-500'
                              : 'bg-sky-600 text-white border-sky-600'
                            : 'bg-white text-slate-700 border-slate-200 hover:border-slate-400'
                        }`}
                      >
                        路線 {route.routeNo}・{route.vehicleType}
                        {metrics.vehicleMeta?.plate ? `（${metrics.vehicleMeta.plate}）` : ''}
                      </button>
                    ))}
                  </div>
                )}
                {activeDriverItem && renderDriverRoute(activeDriverItem)}
              </>
            )}
          </section>
        )}

        {/* ============================================================ */}
        {/* 分頁一：配送彙整表 */}
        {/* ============================================================ */}
        {activeMainTab === 'summary' && (
          <section className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
            {/* 小分頁列（大樹、佑全、正光）＋ 手動修改表格標題 ＋ 實際日期同步列 */}
            <div className="p-4 sm:p-5 border-b border-slate-200 space-y-3.5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-3">
                  <span className="text-xs font-bold text-slate-500">倉別分頁</span>
                  <div className="inline-flex bg-slate-100 p-1 rounded-xl border border-slate-200">
                    {allowedWarehouses.map((wh) => (
                      <button
                        key={wh}
                        type="button"
                        onClick={() => setSummarySubTab(wh)}
                        className={`px-4 py-1.5 rounded-lg text-xs sm:text-sm font-bold transition ${
                          summarySubTab === wh
                            ? 'bg-teal-600 text-white shadow-sm'
                            : 'text-slate-600 hover:text-slate-900'
                        }`}
                      >
                        {wh}
                      </button>
                    ))}
                  </div>

                  {isAdmin && (
                  <button
                    type="button"
                    onClick={() => {
                      setDraftHeaders({ ...summaryHeaders });
                      setShowHeaderModal(true);
                    }}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold transition"
                  >
                    <Edit3 className="w-3.5 h-3.5 text-teal-600" />
                    <span>手動修改表格標題</span>
                  </button>
                  )}
                </div>

                <div className="text-xs text-slate-500">
                  {isAdmin ? '點選右側「手輸明細」可快速填寫門市到店時間與各類箱數' : '此頁為唯讀，請至「手輸專區」填寫您的配送時間與箱數'}
                </div>
              </div>

              {/* 配送日同步實際日期（配送日 ＝ 進貨日） */}
              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => setSelectedDate(todayStr)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-teal-50 hover:bg-teal-100 border border-teal-200 text-teal-800 text-xs font-bold transition"
                >
                  <Calendar className="w-3.5 h-3.5 text-teal-600" />
                  <span>
                    實際今日：{formatSlashDate(todayStr)} ({getWeekdayInfo(todayStr).label})
                  </span>
                </button>

                <div className="inline-flex items-center bg-white border border-slate-300 rounded-xl overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setSelectedDate((d) => addDaysToDateStr(d, -1))}
                    className="px-2.5 py-1.5 hover:bg-slate-100 text-slate-600 transition"
                    title="前一天"
                  >
                    <ChevronLeft className="w-4 h-4" />
                  </button>
                  <input
                    type="date"
                    value={selectedDate}
                    onChange={(e) => {
                      if (e.target.value) setSelectedDate(e.target.value);
                    }}
                    className="px-2 py-1 text-xs sm:text-sm font-mono font-bold text-slate-800 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => setSelectedDate((d) => addDaysToDateStr(d, 1))}
                    className="px-2.5 py-1.5 hover:bg-slate-100 text-slate-600 transition"
                    title="後一天"
                  >
                    <ChevronRight className="w-4 h-4" />
                  </button>
                </div>

                <div className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-indigo-50 border border-indigo-200 text-indigo-800 text-xs font-bold">
                  <span>
                    配送日：{formatSlashDate(selectedDate)} ({selectedWeekday.label}) ＝ 進貨日：
                    {formatSlashDate(selectedDate)}
                  </span>
                </div>
              </div>
            </div>

            {/* 配送彙整表主表格 */}
            <fieldset disabled={!isAdmin} className="min-w-0 border-0 p-0 m-0">
            <div className="overflow-x-auto">
              <table className="w-full text-xs sm:text-sm border-collapse min-w-[1720px]">
                <thead>
                  <tr className="bg-slate-800 text-white">
                    {SUMMARY_HEADER_KEYS.map((colKey) => (
                      <th
                        key={colKey}
                        className="px-2.5 py-3 text-center font-bold border-r border-slate-700 whitespace-nowrap"
                      >
                        {summaryHeaders[colKey] || DEFAULT_SUMMARY_HEADERS[colKey]}
                      </th>
                    ))}
                    <th className="px-3 py-3 text-center font-bold whitespace-nowrap">
                      手輸明細 / 操作
                    </th>
                  </tr>
                </thead>

                <tbody className="divide-y divide-slate-200">
                  {summaryComputedList.length === 0 && (
                    <tr>
                      <td
                        colSpan={SUMMARY_HEADER_KEYS.length + 1}
                        className="px-4 py-8 text-center text-slate-400 text-xs sm:text-sm bg-slate-50/40"
                      >
                        {isAdmin ? '當日預設不出車（尚無配送路線），如臨時出車請點選下方「＋新增常溫車路線」或「＋新增GDP溫控車路線」' : '當日尚無您的配送路線'}
                      </td>
                    </tr>
                  )}
                  {summaryComputedList.map(({ route, metrics }) => {
                    const ov = route.manualOverrides || {};
                    const distOptions = getDistributorOptionsForWarehouse(summarySubTab);

                    return (
                      <tr
                        key={route.id}
                        className="hover:bg-slate-50/80 transition-colors"
                      >
                        {/* 1. 路線 */}
                        <td className="px-2 py-2.5 text-center border-r border-slate-100">
                          <input
                            type="text"
                            value={route.routeNo}
                            onChange={(e) =>
                              updateRouteField(
                                selectedDate,
                                summarySubTab,
                                route.id,
                                'routeNo',
                                e.target.value
                              )
                            }
                            className="w-12 text-center font-mono font-bold rounded-lg border border-slate-200 py-1 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                          />
                        </td>

                        {/* 2. 車型 */}
                        <td className="px-2.5 py-2.5 text-center border-r border-slate-100">
                          <div className="flex flex-col items-center gap-0.5">
                            <select
                              value={route.vehicleType}
                              onChange={(e) =>
                                updateRouteField(
                                  selectedDate,
                                  summarySubTab,
                                  route.id,
                                  'vehicleType',
                                  e.target.value
                                )
                              }
                              className={`px-2.5 py-1 rounded-lg text-xs font-bold border focus:outline-none ${
                                metrics.isNormal
                                  ? 'bg-amber-50 text-amber-800 border-amber-200'
                                  : 'bg-sky-50 text-sky-800 border-sky-200'
                              }`}
                            >
                              <option value="常溫車">常溫車</option>
                              <option value="GDP溫控車">GDP溫控車</option>
                            </select>
                            {(metrics.vehicleMeta?.plate || metrics.vehicleMeta?.driver) && (
                              <span className="text-[10px] text-slate-400 font-mono">
                                {metrics.vehicleMeta.plate} {metrics.vehicleMeta.driver}
                              </span>
                            )}
                          </div>
                        </td>

                        {/* 3. 配送商 */}
                        <td className="px-2 py-2.5 text-center border-r border-slate-100">
                          <select
                            value={route.distributor}
                            onChange={(e) =>
                              updateRouteField(
                                selectedDate,
                                summarySubTab,
                                route.id,
                                'distributor',
                                e.target.value
                              )
                            }
                            className="px-2 py-1 rounded-lg border border-slate-200 bg-white text-xs font-semibold text-slate-700 focus:outline-none focus:ring-2 focus:ring-teal-500"
                          >
                            {distOptions.map((d) => (
                              <option key={d} value={d}>
                                {d}
                              </option>
                            ))}
                          </select>
                        </td>

                        {/* 4. 車型箱數 */}
                        <td className="px-2 py-2.5 text-center border-r border-slate-100">
                          <div className="inline-flex items-center gap-1">
                            <input
                              type="number"
                              min="0"
                              value={
                                route.customCapacity !== '' && route.customCapacity !== undefined
                                  ? route.customCapacity
                                  : metrics.capacity
                              }
                              onChange={(e) =>
                                updateRouteField(
                                  selectedDate,
                                  summarySubTab,
                                  route.id,
                                  'customCapacity',
                                  e.target.value
                                )
                              }
                              className="w-16 text-center font-mono font-bold rounded-lg border border-slate-200 py-1 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                            />
                            <span className="text-[11px] text-slate-400">箱</span>
                          </div>
                        </td>

                        {/* 5. 實際箱數 */}
                        <td className="px-2 py-2.5 text-center border-r border-slate-100">
                          <input
                            type="number"
                            min="0"
                            value={
                              ov.actualBoxes !== '' && ov.actualBoxes !== undefined
                                ? ov.actualBoxes
                                : metrics.actualBoxes
                            }
                            onChange={(e) =>
                              updateRouteOverrideField(
                                selectedDate,
                                summarySubTab,
                                route.id,
                                'actualBoxes',
                                e.target.value
                              )
                            }
                            className="w-16 text-center font-mono font-bold rounded-lg border border-teal-200 bg-teal-50/40 text-teal-800 py-1 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                          />
                        </td>

                        {/* 6. 裝載率 */}
                        <td className="px-2.5 py-2.5 text-center border-r border-slate-100 min-w-[92px]">
                          <div className="flex flex-col items-center gap-1">
                            <span
                              className={`font-mono font-bold text-xs ${
                                metrics.loadRateNum > 100
                                  ? 'text-rose-600'
                                  : 'text-slate-700'
                              }`}
                            >
                              {metrics.loadRateStr}
                            </span>
                            <div className="w-16 h-1.5 rounded-full bg-slate-200 overflow-hidden">
                              <div
                                className={`h-full rounded-full transition-all ${
                                  metrics.loadRateNum > 100
                                    ? 'bg-rose-500'
                                    : metrics.isNormal
                                    ? 'bg-amber-500'
                                    : 'bg-sky-500'
                                }`}
                                style={{
                                  width: `${Math.min(100, Math.max(0, metrics.loadRateNum))}%`
                                }}
                              />
                            </div>
                          </div>
                        </td>

                        {/* 7. 首店時間 */}
                        <td className="px-2 py-2.5 text-center border-r border-slate-100">
                          <input
                            type="text"
                            placeholder="--:--"
                            value={
                              ov.firstStoreTime !== '' && ov.firstStoreTime !== undefined
                                ? ov.firstStoreTime
                                : metrics.firstStoreTime
                            }
                            onChange={(e) =>
                              updateRouteOverrideField(
                                selectedDate,
                                summarySubTab,
                                route.id,
                                'firstStoreTime',
                                e.target.value
                              )
                            }
                            onBlur={(e) =>
                              updateRouteOverrideField(
                                selectedDate,
                                summarySubTab,
                                route.id,
                                'firstStoreTime',
                                normalizeTimeInput(e.target.value)
                              )
                            }
                            className="w-16 text-center font-mono text-xs rounded-lg border border-slate-200 py-1 focus:outline-none focus:ring-2 focus:ring-teal-500"
                          />
                        </td>

                        {/* 8. 末店時間 */}
                        <td className="px-2 py-2.5 text-center border-r border-slate-100">
                          <input
                            type="text"
                            placeholder="--:--"
                            value={
                              ov.lastStoreTime !== '' && ov.lastStoreTime !== undefined
                                ? ov.lastStoreTime
                                : metrics.lastStoreTime
                            }
                            onChange={(e) =>
                              updateRouteOverrideField(
                                selectedDate,
                                summarySubTab,
                                route.id,
                                'lastStoreTime',
                                e.target.value
                              )
                            }
                            onBlur={(e) =>
                              updateRouteOverrideField(
                                selectedDate,
                                summarySubTab,
                                route.id,
                                'lastStoreTime',
                                normalizeTimeInput(e.target.value)
                              )
                            }
                            className="w-16 text-center font-mono text-xs rounded-lg border border-slate-200 py-1 focus:outline-none focus:ring-2 focus:ring-teal-500"
                          />
                        </td>

                        {/* 9. 作業工時 (末店 - 首店) */}
                        <td className="px-2.5 py-2.5 text-center border-r border-slate-100 font-mono font-bold text-slate-800">
                          {metrics.workDurationStr}
                        </td>

                        {/* 10. 疊貨工時 (預設 00:30) */}
                        <td className="px-2 py-2.5 text-center border-r border-slate-100">
                          <input
                            type="text"
                            value={route.stackingDuration}
                            onChange={(e) =>
                              updateRouteField(
                                selectedDate,
                                summarySubTab,
                                route.id,
                                'stackingDuration',
                                e.target.value
                              )
                            }
                            onBlur={(e) =>
                              updateRouteField(
                                selectedDate,
                                summarySubTab,
                                route.id,
                                'stackingDuration',
                                normalizeTimeInput(e.target.value)
                              )
                            }
                            className="w-16 text-center font-mono text-xs rounded-lg border border-slate-200 py-1 focus:outline-none focus:ring-2 focus:ring-teal-500"
                          />
                        </td>

                        {/* 11. 至第一店時間 (常溫車計入公式；GDP車顯示 —) */}
                        <td className="px-2 py-2.5 text-center border-r border-slate-100">
                          {metrics.isNormal ? (
                            <input
                              type="text"
                              value={
                                ov.toFirstStoreDuration !== '' &&
                                ov.toFirstStoreDuration !== undefined
                                  ? ov.toFirstStoreDuration
                                  : metrics.toFirstStoreStr
                              }
                              onChange={(e) =>
                                updateRouteOverrideField(
                                  selectedDate,
                                  summarySubTab,
                                  route.id,
                                  'toFirstStoreDuration',
                                  e.target.value
                                )
                              }
                              onBlur={(e) =>
                                updateRouteOverrideField(
                                  selectedDate,
                                  summarySubTab,
                                  route.id,
                                  'toFirstStoreDuration',
                                  normalizeTimeInput(e.target.value)
                                )
                              }
                              className="w-16 text-center font-mono text-xs rounded-lg border border-slate-200 py-1 focus:outline-none focus:ring-2 focus:ring-teal-500"
                            />
                          ) : (
                            <span className="text-slate-300 font-mono">-</span>
                          )}
                        </td>

                        {/* 12. 至秀水時間 (GDP車計入公式；常溫車顯示 —) */}
                        <td className="px-2 py-2.5 text-center border-r border-slate-100">
                          {!metrics.isNormal ? (
                            <input
                              type="text"
                              value={
                                ov.toXiushuiDuration !== '' && ov.toXiushuiDuration !== undefined
                                  ? ov.toXiushuiDuration
                                  : metrics.toXiushuiStr
                              }
                              onChange={(e) =>
                                updateRouteOverrideField(
                                  selectedDate,
                                  summarySubTab,
                                  route.id,
                                  'toXiushuiDuration',
                                  e.target.value
                                )
                              }
                              onBlur={(e) =>
                                updateRouteOverrideField(
                                  selectedDate,
                                  summarySubTab,
                                  route.id,
                                  'toXiushuiDuration',
                                  normalizeTimeInput(e.target.value)
                                )
                              }
                              className="w-16 text-center font-mono text-xs rounded-lg border border-slate-200 py-1 focus:outline-none focus:ring-2 focus:ring-teal-500"
                            />
                          ) : (
                            <span className="text-slate-300 font-mono">-</span>
                          )}
                        </td>

                        {/* 13. 秀水至第一店時間 (GDP車計入公式；常溫車顯示 —) */}
                        <td className="px-2 py-2.5 text-center border-r border-slate-100">
                          {!metrics.isNormal ? (
                            <input
                              type="text"
                              value={
                                ov.xiushuiToFirstDuration !== '' &&
                                ov.xiushuiToFirstDuration !== undefined
                                  ? ov.xiushuiToFirstDuration
                                  : metrics.xiushuiToFirstStr
                              }
                              onChange={(e) =>
                                updateRouteOverrideField(
                                  selectedDate,
                                  summarySubTab,
                                  route.id,
                                  'xiushuiToFirstDuration',
                                  e.target.value
                                )
                              }
                              onBlur={(e) =>
                                updateRouteOverrideField(
                                  selectedDate,
                                  summarySubTab,
                                  route.id,
                                  'xiushuiToFirstDuration',
                                  normalizeTimeInput(e.target.value)
                                )
                              }
                              className="w-16 text-center font-mono text-xs rounded-lg border border-slate-200 py-1 focus:outline-none focus:ring-2 focus:ring-teal-500"
                            />
                          ) : (
                            <span className="text-slate-300 font-mono">-</span>
                          )}
                        </td>

                        {/* 14. 返回大肚倉 */}
                        <td className="px-2 py-2.5 text-center border-r border-slate-100">
                          <input
                            type="text"
                            value={
                              ov.returnDaduDuration !== '' && ov.returnDaduDuration !== undefined
                                ? ov.returnDaduDuration
                                : metrics.returnDaduStr
                            }
                            onChange={(e) =>
                              updateRouteOverrideField(
                                selectedDate,
                                summarySubTab,
                                route.id,
                                'returnDaduDuration',
                                e.target.value
                              )
                            }
                            onBlur={(e) =>
                              updateRouteOverrideField(
                                selectedDate,
                                summarySubTab,
                                route.id,
                                'returnDaduDuration',
                                normalizeTimeInput(e.target.value)
                              )
                            }
                            className="w-16 text-center font-mono text-xs rounded-lg border border-slate-200 py-1 focus:outline-none focus:ring-2 focus:ring-teal-500"
                          />
                        </td>

                        {/* 15. 下貨工時 (預設 00:30) */}
                        <td className="px-2 py-2.5 text-center border-r border-slate-100">
                          <input
                            type="text"
                            value={route.unloadingDuration}
                            onChange={(e) =>
                              updateRouteField(
                                selectedDate,
                                summarySubTab,
                                route.id,
                                'unloadingDuration',
                                e.target.value
                              )
                            }
                            onBlur={(e) =>
                              updateRouteField(
                                selectedDate,
                                summarySubTab,
                                route.id,
                                'unloadingDuration',
                                normalizeTimeInput(e.target.value)
                              )
                            }
                            className="w-16 text-center font-mono text-xs rounded-lg border border-slate-200 py-1 focus:outline-none focus:ring-2 focus:ring-teal-500"
                          />
                        </td>

                        {/* 16. 合計工時 */}
                        <td className="px-3 py-2.5 text-center border-r border-slate-100 bg-teal-50/60">
                          <span className="font-mono font-extrabold text-sm text-teal-800 px-2.5 py-1 rounded-lg bg-teal-100/80">
                            {metrics.totalDurationStr}
                          </span>
                        </td>

                        {/* 17. 里程（出車大肚倉至返廠公里數，自動依路線計算並支援手動微調） */}
                        <td
                          className="px-2.5 py-2.5 text-center border-r border-slate-100 bg-indigo-50/30 min-w-[108px]"
                          title={metrics.mileageRouteDesc}
                        >
                          <div className="flex flex-col items-center gap-1">
                            <div className="flex items-center justify-center gap-1">
                              <input
                                type="number"
                                min="0"
                                step="0.1"
                                value={
                                  ov.mileage !== '' && ov.mileage !== undefined
                                    ? ov.mileage
                                    : metrics.mileage
                                }
                                onChange={(e) =>
                                  updateRouteOverrideField(
                                    selectedDate,
                                    summarySubTab,
                                    route.id,
                                    'mileage',
                                    e.target.value
                                  )
                                }
                                className="w-16 text-center font-mono font-bold text-xs rounded-lg border border-indigo-200 bg-white text-indigo-800 py-1 focus:outline-none focus:ring-2 focus:ring-teal-500"
                              />
                              <span className="text-[11px] text-slate-500">km</span>
                            </div>
                            {ov.mileage !== '' && ov.mileage !== undefined && (
                              <button
                                type="button"
                                onClick={() =>
                                  updateRouteOverrideField(
                                    selectedDate,
                                    summarySubTab,
                                    route.id,
                                    'mileage',
                                    ''
                                  )
                                }
                                className="text-[10px] text-indigo-700 hover:underline"
                              >
                                還原({metrics.autoMileage})
                              </button>
                            )}
                            {metrics.mileageSource !== 'none' && (
                              <span
                                className={`text-[10px] font-semibold ${
                                  ov.mileage !== '' && ov.mileage !== undefined
                                    ? 'text-slate-400'
                                    : metrics.mileageSource === 'road'
                                    ? 'text-emerald-700'
                                    : 'text-amber-600'
                                }`}
                              >
                                {ov.mileage !== '' && ov.mileage !== undefined
                                  ? '手動輸入'
                                  : metrics.mileageSource === 'road'
                                  ? '實際道路里程'
                                  : ROUTE_KM_FAILED_AT.has(metrics.mileageChainKey)
                                  ? '估算（無法連線路線服務）'
                                  : '估算（查詢實際里程中…）'}
                              </span>
                            )}
                          </div>
                        </td>

                        {/* 18. 運費（正光二車型自動帶入 2500 元/台，爆量自動再加 2500 元；亦支援各倉自訂運費帶入） */}
                        <td className="px-2.5 py-2.5 text-center border-r border-slate-100 bg-amber-50/30 min-w-[118px]">
                          <div className="flex flex-col items-center gap-1">
                            <div className="flex items-center justify-center gap-1">
                              <input
                                type="number"
                                min="0"
                                step="100"
                                value={
                                  ov.freight !== '' && ov.freight !== undefined
                                    ? ov.freight
                                    : metrics.freight
                                }
                                onChange={(e) =>
                                  updateRouteOverrideField(
                                    selectedDate,
                                    summarySubTab,
                                    route.id,
                                    'freight',
                                    e.target.value
                                  )
                                }
                                className={`w-20 text-center font-mono font-bold text-xs rounded-lg border py-1 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500 ${
                                  metrics.isOverload
                                    ? 'border-rose-300 bg-rose-50 text-rose-700'
                                    : 'border-slate-300 bg-white text-slate-800'
                                }`}
                              />
                              <span className="text-[11px] text-slate-500">元</span>
                            </div>

                            <div className="flex items-center gap-1">
                              {metrics.isAutoOverload ? (
                                <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-rose-100 text-rose-700">
                                  爆量 +{metrics.overloadExtra}
                                </span>
                              ) : (
                                metrics.baseFreight > 0 && (
                                  <button
                                    type="button"
                                    onClick={() =>
                                      updateRouteOverrideField(
                                        selectedDate,
                                        summarySubTab,
                                        route.id,
                                        'manualOverload',
                                        !ov.manualOverload
                                      )
                                    }
                                    className={`text-[10px] px-1.5 py-0.5 rounded border transition ${
                                      ov.manualOverload
                                        ? 'bg-rose-100 text-rose-700 border-rose-300 font-bold'
                                        : 'bg-slate-100 text-slate-500 border-slate-200 hover:border-slate-300'
                                    }`}
                                    title="點擊切換爆量加計運費"
                                  >
                                    {ov.manualOverload
                                      ? `爆量 +${metrics.overloadExtra}`
                                      : '+爆量'}
                                  </button>
                                )
                              )}

                              {ov.freight !== '' && ov.freight !== undefined && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    updateRouteOverrideField(
                                      selectedDate,
                                      summarySubTab,
                                      route.id,
                                      'freight',
                                      ''
                                    )
                                  }
                                  className="text-[10px] text-amber-700 hover:underline"
                                >
                                  還原({metrics.autoFreight})
                                </button>
                              )}
                            </div>
                          </div>
                        </td>

                        {/* 操作欄：跳轉手輸明細或刪除路線 */}
                        <td className="px-2.5 py-2.5 text-center whitespace-nowrap">
                          {isAdmin ? (
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => {
                                setManualSubTab(summarySubTab);
                                setActiveMainTab('manual');
                              }}
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold transition"
                            >
                              <span>手輸明細</span>
                              <ArrowRight className="w-3 h-3" />
                            </button>
                            <button
                              type="button"
                              onClick={() => deleteRoute(selectedDate, summarySubTab, route.id)}
                              className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
                              title="刪除此路線"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          </div>
                          ) : (
                            <span className="text-[11px] text-slate-400">唯讀</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>

                {/* 底部當日總計列 */}
                <tfoot>
                  <tr className="bg-slate-100/90 border-t-2 border-slate-300 font-bold text-slate-800">
                    <td colSpan={3} className="px-3 py-3 text-right">
                      {summarySubTab}倉 當日總計（共 {summaryComputedList.length} 路線）：
                    </td>
                    <td className="px-2 py-3 text-center font-mono">{summaryTotals.cap} 箱</td>
                    <td className="px-2 py-3 text-center font-mono text-teal-700">
                      {summaryTotals.act} 箱
                    </td>
                    <td className="px-2 py-3 text-center font-mono">{summaryTotals.rate}</td>
                    <td colSpan={2} className="px-2 py-3 text-center text-slate-400">
                      —
                    </td>
                    <td className="px-2 py-3 text-center font-mono">{summaryTotals.workStr}</td>
                    <td colSpan={6} className="px-2 py-3 text-right text-xs text-slate-500">
                      全部路線合計總工時 / 總里程 / 總運費：
                    </td>
                    <td className="px-3 py-3 text-center font-mono text-base text-teal-800 bg-teal-100/60">
                      {summaryTotals.totalStr}
                    </td>
                    <td className="px-3 py-3 text-center font-mono text-sm text-indigo-800 bg-indigo-50/80 whitespace-nowrap">
                      {summaryTotals.mileageSum} km
                    </td>
                    <td className="px-3 py-3 text-center font-mono text-sm text-amber-800 bg-amber-50/90 whitespace-nowrap">
                      {summaryTotals.freightSum.toLocaleString()} 元
                    </td>
                    <td className="px-2 py-3" />
                  </tr>
                </tfoot>
              </table>
            </div>
            </fieldset>

            {/* 底部新增路線按鈕與工時公式說明 */}
            <div className="p-4 sm:p-5 bg-slate-50/70 border-t border-slate-200 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
              <div className={`flex flex-wrap items-center gap-2.5 ${isAdmin ? '' : 'hidden'}`}>
                <button
                  type="button"
                  onClick={() => addNewRoute(selectedDate, summarySubTab, '常溫車')}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-600 text-white text-xs sm:text-sm font-bold shadow-sm transition"
                >
                  <Plus className="w-4 h-4" />
                  <span>新增常溫車路線</span>
                </button>
                <button
                  type="button"
                  onClick={() => addNewRoute(selectedDate, summarySubTab, 'GDP溫控車')}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-700 text-white text-xs sm:text-sm font-bold shadow-sm transition"
                >
                  <Plus className="w-4 h-4" />
                  <span>新增GDP溫控車路線</span>
                </button>
              </div>

              <div className="bg-white rounded-xl border border-slate-200 px-4 py-2.5 text-xs text-slate-600 space-y-1">
                <div className="flex items-start gap-2">
                  <span className="w-2 h-2 rounded-full bg-amber-500 mt-1 shrink-0" />
                  <span>
                    <strong className="text-slate-800">常溫車合計工時</strong> ＝ 作業工時(末店-首店) ＋
                    疊貨工時(預設00:30) ＋ 至第一店時間 ＋ 返回大肚倉時間 ＋ 下貨工時(預設00:30)
                  </span>
                </div>
                <div className="flex items-start gap-2">
                  <span className="w-2 h-2 rounded-full bg-sky-500 mt-1 shrink-0" />
                  <span>
                    <strong className="text-slate-800">GDP車合計工時</strong> ＝ 作業工時(末店-首店) ＋
                    疊貨工時(預設00:30) ＋ 至正光秀水時間 ＋ 秀水至第一店時間 ＋ 返回大肚倉 ＋
                    下貨工時(預設00:30)
                  </span>
                </div>
                <div className="flex items-start gap-2">
                  <span className="w-2 h-2 rounded-full bg-indigo-500 mt-1 shrink-0" />
                  <span>
                    <strong className="text-slate-800">出返廠里程</strong> ＝ 大肚倉出車 →（GDP經正光秀水）→
                    依序配送各藥局門市 → 返回大肚倉（自動計算全程公里數，亦支援手動微調）
                  </span>
                </div>
              </div>
            </div>
          </section>
        )}

        {/* ============================================================ */}
        {/* 分頁二：手輸專區（配送時間及箱數） */}
        {/* ============================================================ */}
        {activeMainTab === 'manual' && (
          <section className="space-y-5">
            {/* 手輸專區頂部倉別切換與日期列 */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-4 sm:p-5 flex flex-wrap items-center justify-between gap-4">
              <div className="flex flex-wrap items-center gap-3">
                <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl bg-teal-50 text-teal-800 border border-teal-200 text-xs sm:text-sm font-extrabold">
                  <Clock className="w-4 h-4 text-teal-600" />
                  <span>分頁名稱：配送時間及箱數</span>
                </div>

                <div className="inline-flex bg-slate-100 p-1 rounded-xl border border-slate-200">
                  {allowedWarehouses.map((wh) => (
                    <button
                      key={wh}
                      type="button"
                      onClick={() => setManualSubTab(wh)}
                      className={`px-4 py-1.5 rounded-lg text-xs sm:text-sm font-bold transition ${
                        manualSubTab === wh
                          ? 'bg-teal-600 text-white shadow-sm'
                          : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      {wh}
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                <div className="inline-flex items-center bg-white border border-slate-300 rounded-xl overflow-hidden">
                  <button
                    type="button"
                    onClick={() => setSelectedDate((d) => addDaysToDateStr(d, -1))}
                    className="px-2.5 py-1.5 hover:bg-slate-100 text-slate-600 transition"
                  >
                    <ChevronLeft className="w-4 h-4" />
                  </button>
                  <input
                    type="date"
                    value={selectedDate}
                    onChange={(e) => {
                      if (e.target.value) setSelectedDate(e.target.value);
                    }}
                    className="px-2 py-1 text-xs sm:text-sm font-mono font-bold text-slate-800 focus:outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => setSelectedDate((d) => addDaysToDateStr(d, 1))}
                    className="px-2.5 py-1.5 hover:bg-slate-100 text-slate-600 transition"
                  >
                    <ChevronRight className="w-4 h-4" />
                  </button>
                </div>

                <span className="text-xs font-bold text-indigo-700 bg-indigo-50 border border-indigo-200 px-3 py-1.5 rounded-xl">
                  配送日＝進貨日：{formatSlashDate(selectedDate)} ({selectedWeekday.label})
                </span>
              </div>
            </div>

            {/* 逐條路線手輸卡片 */}
            {manualComputedList.length === 0 && (
              <div className="bg-white rounded-2xl border border-dashed border-slate-300 p-8 text-center text-slate-400 text-xs sm:text-sm">
                {isAdmin ? '當日預設不出車（尚無手輸配送單），如臨時出車請點選下方「＋新增常溫車手輸單」或「＋新增GDP溫控車手輸單」' : '當日尚無您的配送單'}
              </div>
            )}
            {manualComputedList.map(({ route, metrics }) => {
              const whCfg = warehouseConfigs[manualSubTab] || createBlankWarehouseConfig();
              const distOptions = getDistributorOptionsForWarehouse(manualSubTab);
              const scheduleRules = (whCfg.scheduleRules || []).filter(
                (r) => isAdmin || r.vehicleType === route.vehicleType
              );

              return (
                <div
                  key={route.id}
                  className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden"
                >
                  {/* 路線標題列 */}
                  <div className="px-4 sm:px-6 py-3.5 bg-slate-800 text-white flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-3">
                      <span className="px-2.5 py-1 rounded-lg bg-slate-700 text-xs font-mono font-bold">
                        路線 {route.routeNo}
                      </span>
                      <span
                        className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-bold ${
                          metrics.isNormal
                            ? 'bg-amber-400/20 text-amber-200 border border-amber-400/40'
                            : 'bg-sky-400/20 text-sky-200 border border-sky-400/40'
                        }`}
                      >
                        {metrics.isNormal ? (
                          <Truck className="w-3.5 h-3.5" />
                        ) : (
                          <Snowflake className="w-3.5 h-3.5" />
                        )}
                        <span>
                          {route.vehicleType}
                          {metrics.vehicleMeta?.plate
                            ? `（${metrics.vehicleMeta.plate}・${metrics.vehicleMeta.driver || ''}）`
                            : ''}
                        </span>
                      </span>
                      <span className="text-xs text-slate-300 font-mono">
                        裝載率：{metrics.actualBoxes} / {metrics.capacity} 箱 ({metrics.loadRateStr})
                      </span>
                      <span className="text-xs text-teal-300 font-mono font-bold">
                        預估合計工時：{metrics.totalDurationStr}
                      </span>
                      <span className="text-xs text-amber-300 font-mono font-bold">
                        運費：{metrics.freight.toLocaleString()} 元
                        {metrics.isOverload ? ' (含爆量加計)' : ''}
                      </span>
                      <label
                        className="inline-flex items-center gap-1 text-xs text-slate-300"
                        title="空白＝與配送日相同"
                      >
                        <span>進貨日</span>
                        <input
                          type="date"
                          disabled={!isAdmin}
                          value={route.receiveDate || ''}
                          onChange={(e) =>
                            updateRouteField(
                              selectedDate,
                              manualSubTab,
                              route.id,
                              'receiveDate',
                              e.target.value
                            )
                          }
                          className="px-1.5 py-0.5 rounded bg-slate-700 text-white text-xs font-mono border border-slate-600 disabled:opacity-60"
                        />
                      </label>
                    </div>

                    <button
                      type="button"
                      onClick={() => deleteRoute(selectedDate, manualSubTab, route.id)}
                      className={`inline-flex items-center gap-1 text-xs text-rose-300 hover:text-rose-200 transition ${isAdmin ? '' : 'hidden'}`}
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>刪除此路線</span>
                    </button>
                  </div>

                  <div className="p-4 sm:p-6 space-y-6">
                    {/* 【上半部】最上方標題設定：專車型、配送商、出發時間、至秀水、秀水出發、至第一店時間、返回大肚倉 */}
                    <div className="space-y-2">
                      <div className="text-xs font-bold text-slate-600">
                        【上半部】行車與出返倉時間設定（可輸入 4 碼數字如 0830 自動轉為 08:30）
                      </div>
                      <div className="overflow-x-auto rounded-xl border border-slate-200">
                        <table className="w-full text-xs sm:text-sm border-collapse min-w-[820px]">
                          <thead>
                            <tr className="bg-slate-700 text-white">
                              <th className="px-3 py-2.5 text-center font-bold border-r border-slate-600">
                                專車型
                              </th>
                              <th className="px-3 py-2.5 text-center font-bold border-r border-slate-600">
                                配送商
                              </th>
                              <th className="px-3 py-2.5 text-center font-bold border-r border-slate-600">
                                出發時間
                              </th>
                              <th className="px-3 py-2.5 text-center font-bold border-r border-slate-600">
                                至秀水
                              </th>
                              <th className="px-3 py-2.5 text-center font-bold border-r border-slate-600">
                                秀水出發
                              </th>
                              <th className="px-3 py-2.5 text-center font-bold border-r border-slate-600">
                                至第一店時間
                              </th>
                              <th className="px-3 py-2.5 text-center font-bold">返回大肚倉</th>
                            </tr>
                          </thead>
                          <tbody>
                            <tr className="bg-slate-50/50">
                              <td className="p-2.5 text-center border-r border-slate-200">
                                <select
                                  value={route.vehicleType}
                                  onChange={(e) =>
                                    updateRouteField(
                                      selectedDate,
                                      manualSubTab,
                                      route.id,
                                      'vehicleType',
                                      e.target.value
                                    )
                                  }
                                  disabled={!isAdmin}
                                  className="w-full max-w-[140px] px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs sm:text-sm font-bold text-slate-800"
                                >
                                  <option value="常溫車">常溫車</option>
                                  <option value="GDP溫控車">GDP溫控車</option>
                                </select>
                              </td>

                              <td className="p-2.5 text-center border-r border-slate-200">
                                <select
                                  value={route.distributor}
                                  onChange={(e) =>
                                    updateRouteField(
                                      selectedDate,
                                      manualSubTab,
                                      route.id,
                                      'distributor',
                                      e.target.value
                                    )
                                  }
                                  disabled={!isAdmin}
                                  className="w-full max-w-[120px] px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs sm:text-sm font-semibold text-slate-800"
                                >
                                  {distOptions.map((d) => (
                                    <option key={d} value={d}>
                                      {d}
                                    </option>
                                  ))}
                                </select>
                              </td>

                              <td className="p-2.5 text-center border-r border-slate-200">
                                <input
                                  type="text"
                                  placeholder="例 08:00"
                                  value={route.departTime}
                                  onChange={(e) =>
                                    updateRouteField(
                                      selectedDate,
                                      manualSubTab,
                                      route.id,
                                      'departTime',
                                      e.target.value
                                    )
                                  }
                                  onBlur={(e) =>
                                    updateRouteField(
                                      selectedDate,
                                      manualSubTab,
                                      route.id,
                                      'departTime',
                                      normalizeTimeInput(e.target.value)
                                    )
                                  }
                                  className="w-28 text-center font-mono px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                                />
                              </td>

                              <td className="p-2.5 text-center border-r border-slate-200">
                                {metrics.isNormal ? (
                                  <span className="inline-block px-3 py-1.5 rounded-lg bg-slate-100 text-slate-400 text-xs">
                                    常溫免填
                                  </span>
                                ) : (
                                  <div className="flex flex-col items-center gap-1">
                                    <input
                                      type="text"
                                      placeholder="例 08:25"
                                      value={route.arriveXiushui}
                                      onChange={(e) =>
                                        updateRouteField(
                                          selectedDate,
                                          manualSubTab,
                                          route.id,
                                          'arriveXiushui',
                                          e.target.value
                                        )
                                      }
                                      onBlur={(e) =>
                                        updateRouteField(
                                          selectedDate,
                                          manualSubTab,
                                          route.id,
                                          'arriveXiushui',
                                          normalizeTimeInput(e.target.value)
                                        )
                                      }
                                      className="w-28 text-center font-mono px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                                    />
                                    <span className="text-[11px] text-sky-700 font-mono">
                                      至秀水工時 {metrics.toXiushuiStr}
                                    </span>
                                  </div>
                                )}
                              </td>

                              <td className="p-2.5 text-center border-r border-slate-200">
                                {metrics.isNormal ? (
                                  <span className="inline-block px-3 py-1.5 rounded-lg bg-slate-100 text-slate-400 text-xs">
                                    常溫免填
                                  </span>
                                ) : (
                                  <input
                                    type="text"
                                    placeholder="例 08:40"
                                    value={route.departXiushui}
                                    onChange={(e) =>
                                      updateRouteField(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        'departXiushui',
                                        e.target.value
                                      )
                                    }
                                    onBlur={(e) =>
                                      updateRouteField(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        'departXiushui',
                                        normalizeTimeInput(e.target.value)
                                      )
                                    }
                                    className="w-28 text-center font-mono px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                                  />
                                )}
                              </td>

                              <td className="p-2.5 text-center border-r border-slate-200">
                                <div className="flex flex-col items-center gap-1">
                                  <input
                                    type="text"
                                    placeholder="例 08:50"
                                    value={route.arriveFirstStore}
                                    onChange={(e) =>
                                      updateRouteField(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        'arriveFirstStore',
                                        e.target.value
                                      )
                                    }
                                    onBlur={(e) =>
                                      updateRouteField(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        'arriveFirstStore',
                                        normalizeTimeInput(e.target.value)
                                      )
                                    }
                                    className="w-28 text-center font-mono px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                                  />
                                  <span className="text-[11px] text-teal-700 font-mono">
                                    {metrics.isNormal
                                      ? `至第一店工時 ${metrics.toFirstStoreStr}`
                                      : `秀水至第一店 ${metrics.xiushuiToFirstStr}`}
                                  </span>
                                </div>
                              </td>

                              <td className="p-2.5 text-center">
                                <div className="flex flex-col items-center gap-1">
                                  <input
                                    type="text"
                                    placeholder="例 15:00"
                                    value={route.returnDaduTime}
                                    onChange={(e) =>
                                      updateRouteField(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        'returnDaduTime',
                                        e.target.value
                                      )
                                    }
                                    onBlur={(e) =>
                                      updateRouteField(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        'returnDaduTime',
                                        normalizeTimeInput(e.target.value)
                                      )
                                    }
                                    className="w-28 text-center font-mono px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                                  />
                                  <span className="text-[11px] text-teal-700 font-mono">
                                    返倉工時 {metrics.returnDaduStr}
                                  </span>
                                </div>
                              </td>
                            </tr>
                          </tbody>
                        </table>
                      </div>
                    </div>

                    {/* 【下半部】藥局店名、到店時間、箱數、外露箱數、調撥箱數、其他、合計箱數（按 Enter 直接跳下一列） */}
                    <div className="space-y-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="text-xs font-bold text-slate-600">
                          【下半部】藥局門市到店時間與箱數明細（合計箱數 ＝ 箱數 ＋ 外露箱數 ＋ 調撥箱數 ＋
                          其他（回收不計入合計）｜輸入後按 <kbd className="px-1.5 py-0.5 bg-slate-200 rounded text-slate-800 font-mono">Enter</kbd> 直接跳下一列）
                        </div>

                        {scheduleRules.filter((r) => parseStoreListText(r.storesText).length > 0)
                          .length > 0 && (
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-xs text-slate-400">快速帶入排程店名：</span>
                            {scheduleRules
                              .filter((r) => parseStoreListText(r.storesText).length > 0)
                              .map((rule) => (
                                <button
                                  key={rule.id}
                                  type="button"
                                  onClick={() =>
                                    applySchedulePresetToRoute(
                                      selectedDate,
                                      manualSubTab,
                                      route.id,
                                      rule
                                    )
                                  }
                                  className={`px-2.5 py-1 rounded-lg text-xs font-semibold border transition ${
                                    rule.vehicleType === '常溫車'
                                      ? 'bg-amber-50 text-amber-800 border-amber-200 hover:bg-amber-100'
                                      : 'bg-sky-50 text-sky-800 border-sky-200 hover:bg-sky-100'
                                  }`}
                                >
                                  {rule.label || rule.vehicleType} (
                                  {parseStoreListText(rule.storesText).length}店)
                                </button>
                              ))}
                          </div>
                        )}
                      </div>

                      <div className="overflow-x-auto rounded-xl border border-slate-200">
                        <table className="w-full text-xs sm:text-sm border-collapse min-w-[860px]">
                          <thead>
                            <tr className="bg-teal-700 text-white">
                              <th className="px-3 py-2.5 text-left font-bold border-r border-teal-600">
                                藥局店名
                              </th>
                              <th className="px-3 py-2.5 text-center font-bold border-r border-teal-600">
                                到店時間
                              </th>
                              <th className="px-3 py-2.5 text-center font-bold border-r border-teal-600">
                                箱數
                              </th>
                              <th className="px-3 py-2.5 text-center font-bold border-r border-teal-600">
                                外露箱數
                              </th>
                              <th className="px-3 py-2.5 text-center font-bold border-r border-teal-600">
                                調撥箱數
                              </th>
                              <th className="px-3 py-2.5 text-center font-bold border-r border-teal-600">
                                其他
                              </th>
                              <th
                                className="px-3 py-2.5 text-center font-bold border-r border-teal-600 bg-orange-600"
                                title="回收不計入合計箱數"
                              >
                                回收
                              </th>
                              <th className="px-3 py-2.5 text-center font-bold border-r border-teal-600">
                                合計箱數
                              </th>
                              <th className="px-2.5 py-2.5 text-center font-bold w-14">刪除</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-200">
                            {metrics.computedStores.map((st, sIdx) => (
                              <tr key={st.id} className="hover:bg-teal-50/30">
                                <td className="px-3 py-2 border-r border-slate-100">
                                  <input
                                    type="text"
                                    placeholder="輸入藥局店名"
                                    data-route-id={route.id}
                                    data-row-idx={sIdx}
                                    data-col-key="name"
                                    value={st.name}
                                    onChange={(e) =>
                                      updateStoreField(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        st.id,
                                        'name',
                                        e.target.value
                                      )
                                    }
                                    onKeyDown={(e) =>
                                      handleStoreCellKeyDown(e, route.id, sIdx, 'name', st)
                                    }
                                    className="w-full max-w-[200px] px-2.5 py-1.5 rounded-lg border border-slate-200 font-semibold text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                                  />
                                </td>

                                <td className="px-2.5 py-2 text-center border-r border-slate-100">
                                  <input
                                    type="text"
                                    placeholder="HH:MM"
                                    data-route-id={route.id}
                                    data-row-idx={sIdx}
                                    data-col-key="arriveTime"
                                    value={st.arriveTime}
                                    onChange={(e) =>
                                      updateStoreField(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        st.id,
                                        'arriveTime',
                                        e.target.value
                                      )
                                    }
                                    onBlur={(e) =>
                                      updateStoreField(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        st.id,
                                        'arriveTime',
                                        normalizeTimeInput(e.target.value)
                                      )
                                    }
                                    onKeyDown={(e) =>
                                      handleStoreCellKeyDown(e, route.id, sIdx, 'arriveTime', st)
                                    }
                                    className="w-24 text-center font-mono px-2 py-1.5 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-500"
                                  />
                                </td>

                                <td className="px-2.5 py-2 text-center border-r border-slate-100">
                                  <input
                                    type="number"
                                    min="0"
                                    placeholder="0"
                                    data-route-id={route.id}
                                    data-row-idx={sIdx}
                                    data-col-key="boxes"
                                    value={st.boxes}
                                    onChange={(e) =>
                                      updateStoreField(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        st.id,
                                        'boxes',
                                        e.target.value
                                      )
                                    }
                                    onKeyDown={(e) =>
                                      handleStoreCellKeyDown(e, route.id, sIdx, 'boxes', st)
                                    }
                                    className="w-20 text-center font-mono px-2 py-1.5 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-500"
                                  />
                                </td>

                                <td className="px-2.5 py-2 text-center border-r border-slate-100">
                                  <input
                                    type="number"
                                    min="0"
                                    placeholder="0"
                                    data-route-id={route.id}
                                    data-row-idx={sIdx}
                                    data-col-key="exposedBoxes"
                                    value={st.exposedBoxes}
                                    onChange={(e) =>
                                      updateStoreField(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        st.id,
                                        'exposedBoxes',
                                        e.target.value
                                      )
                                    }
                                    onKeyDown={(e) =>
                                      handleStoreCellKeyDown(e, route.id, sIdx, 'exposedBoxes', st)
                                    }
                                    className="w-20 text-center font-mono px-2 py-1.5 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-500"
                                  />
                                </td>

                                <td className="px-2.5 py-2 text-center border-r border-slate-100">
                                  <input
                                    type="number"
                                    min="0"
                                    placeholder="0"
                                    data-route-id={route.id}
                                    data-row-idx={sIdx}
                                    data-col-key="transferBoxes"
                                    value={st.transferBoxes}
                                    onChange={(e) =>
                                      updateStoreField(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        st.id,
                                        'transferBoxes',
                                        e.target.value
                                      )
                                    }
                                    onKeyDown={(e) =>
                                      handleStoreCellKeyDown(e, route.id, sIdx, 'transferBoxes', st)
                                    }
                                    className="w-20 text-center font-mono px-2 py-1.5 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-500"
                                  />
                                </td>

                                <td className="px-2.5 py-2 text-center border-r border-slate-100">
                                  <input
                                    type="number"
                                    min="0"
                                    placeholder="0"
                                    data-route-id={route.id}
                                    data-row-idx={sIdx}
                                    data-col-key="otherBoxes"
                                    value={st.otherBoxes}
                                    onChange={(e) =>
                                      updateStoreField(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        st.id,
                                        'otherBoxes',
                                        e.target.value
                                      )
                                    }
                                    onKeyDown={(e) =>
                                      handleStoreCellKeyDown(e, route.id, sIdx, 'otherBoxes', st)
                                    }
                                    className="w-20 text-center font-mono px-2 py-1.5 rounded-lg border border-slate-200 focus:outline-none focus:ring-2 focus:ring-teal-500"
                                  />
                                </td>

                                <td className="px-2.5 py-2 text-center border-r border-slate-100 bg-orange-50/50">
                                  <input
                                    type="number"
                                    min="0"
                                    placeholder="0"
                                    data-route-id={route.id}
                                    data-row-idx={sIdx}
                                    data-col-key="recycleBoxes"
                                    value={st.recycleBoxes ?? ''}
                                    onChange={(e) =>
                                      updateStoreField(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        st.id,
                                        'recycleBoxes',
                                        e.target.value
                                      )
                                    }
                                    onKeyDown={(e) =>
                                      handleStoreCellKeyDown(e, route.id, sIdx, 'recycleBoxes', st)
                                    }
                                    className="w-20 text-center font-mono px-2 py-1.5 rounded-lg border border-orange-200 focus:outline-none focus:ring-2 focus:ring-orange-400"
                                  />
                                </td>

                                <td className="px-3 py-2 text-center border-r border-slate-100 font-mono font-bold text-teal-800 bg-teal-50/40">
                                  {st.rowTotal}
                                </td>

                                <td className="px-2 py-2 text-center">
                                  <button
                                    type="button"
                                    onClick={() =>
                                      removeStoreRowFromRoute(
                                        selectedDate,
                                        manualSubTab,
                                        route.id,
                                        st.id
                                      )
                                    }
                                    className="p-1 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
                                    title="刪除此門市列"
                                  >
                                    <Trash2 className="w-4 h-4" />
                                  </button>
                                </td>
                              </tr>
                            ))}
                          </tbody>

                          <tfoot>
                            <tr className="bg-slate-100 font-bold text-slate-800 border-t border-slate-300">
                              <td className="px-3 py-2.5">
                                <button
                                  type="button"
                                  onClick={() =>
                                    addStoreRowToRoute(selectedDate, manualSubTab, route.id)
                                  }
                                  className="inline-flex items-center gap-1 px-3 py-1 rounded-lg bg-white border border-slate-300 hover:bg-slate-50 text-xs font-bold text-slate-700 transition"
                                >
                                  <Plus className="w-3.5 h-3.5 text-teal-600" />
                                  <span>新增藥局店名</span>
                                </button>
                              </td>
                              <td className="px-2 py-2.5 text-right text-xs text-slate-500">
                                小計：
                              </td>
                              <td className="px-2 py-2.5 text-center font-mono">
                                {metrics.sumBoxes}
                              </td>
                              <td className="px-2 py-2.5 text-center font-mono">
                                {metrics.sumExposed}
                              </td>
                              <td className="px-2 py-2.5 text-center font-mono">
                                {metrics.sumTransfer}
                              </td>
                              <td className="px-2 py-2.5 text-center font-mono">
                                {metrics.sumOther}
                              </td>
                              <td className="px-2 py-2.5 text-center font-mono text-orange-700 bg-orange-50">
                                {metrics.sumRecycle}
                              </td>
                              <td className="px-3 py-2.5 text-center font-mono text-teal-800 bg-teal-100/70">
                                {metrics.storesTotalBoxes} 箱
                              </td>
                              <td />
                            </tr>
                          </tfoot>
                        </table>
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}

            <div className={`flex flex-wrap items-center gap-3 ${isAdmin ? '' : 'hidden'}`}>
              <button
                type="button"
                onClick={() => addNewRoute(selectedDate, manualSubTab, '常溫車')}
                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-600 text-white text-xs sm:text-sm font-bold shadow-sm transition"
              >
                <Plus className="w-4 h-4" />
                <span>新增常溫車手輸單</span>
              </button>
              <button
                type="button"
                onClick={() => addNewRoute(selectedDate, manualSubTab, 'GDP溫控車')}
                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-sky-600 hover:bg-sky-700 text-white text-xs sm:text-sm font-bold shadow-sm transition"
              >
                <Plus className="w-4 h-4" />
                <span>新增GDP溫控車手輸單</span>
              </button>
            </div>
          </section>
        )}

        {/* ============================================================ */}
        {/* 分頁三：查詢區 */}
        {/* ============================================================ */}
        {activeMainTab === 'query' && (
          <section className="space-y-5">
            {/* 查詢條件設定面板 */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-5 space-y-4">
              <div className="flex items-center gap-2 text-sm font-extrabold text-slate-800">
                <Search className="w-4 h-4 text-teal-600" />
                <span>查詢條件設定（不限制查詢日期區間）</span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-6 gap-3.5 items-end">
                {/* 1. 起始日期 */}
                <div>
                  <label className="block text-xs font-bold text-slate-600 mb-1">
                    起始日期（年/月/日）
                  </label>
                  <input
                    type="date"
                    value={queryStartDate}
                    onChange={(e) => setQueryStartDate(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs sm:text-sm font-mono font-semibold bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>

                {/* 2. 結束日期 */}
                <div>
                  <label className="block text-xs font-bold text-slate-600 mb-1">
                    結束日期（年/月/日）
                  </label>
                  <input
                    type="date"
                    value={queryEndDate}
                    onChange={(e) => setQueryEndDate(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs sm:text-sm font-mono font-semibold bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>

                {/* 3. 日別：日、月 */}
                <div>
                  <label className="block text-xs font-bold text-slate-600 mb-1">日別</label>
                  <div className="grid grid-cols-2 bg-slate-100 p-1 rounded-xl border border-slate-200">
                    {['日', '月'].map((g) => (
                      <button
                        key={g}
                        type="button"
                        onClick={() => setQueryGranularity(g)}
                        className={`py-1.5 rounded-lg text-xs sm:text-sm font-bold transition ${
                          queryGranularity === g
                            ? 'bg-teal-600 text-white shadow-sm'
                            : 'text-slate-600 hover:text-slate-900'
                        }`}
                      >
                        {g}
                      </button>
                    ))}
                  </div>
                </div>

                {/* 4. 項目下拉選單 */}
                <div>
                  <label className="block text-xs font-bold text-slate-600 mb-1">項目</label>
                  <select
                    value={queryVehicleType}
                    disabled={!isAdmin}
                    onChange={(e) => setQueryVehicleType(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs sm:text-sm font-semibold bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                  >
                    <option value="全選">全選</option>
                    <option value="GDP溫控車">GDP溫控車</option>
                    <option value="常溫車">常溫車</option>
                  </select>
                </div>

                {/* 5. 倉別下拉選單 */}
                <div>
                  <label className="block text-xs font-bold text-slate-600 mb-1">倉別</label>
                  <select
                    value={queryWarehouse}
                    disabled={!isAdmin}
                    onChange={(e) => setQueryWarehouse(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs sm:text-sm font-semibold bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                  >
                    <option value="全選">全選</option>
                    <option value="大樹">大樹</option>
                    <option value="佑全">佑全</option>
                    <option value="正光">正光</option>
                  </select>
                </div>

                {/* 6. 配送商下拉選單 */}
                <div>
                  <label className="block text-xs font-bold text-slate-600 mb-1">配送商</label>
                  <select
                    value={queryDistributor}
                    onChange={(e) => setQueryDistributor(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 text-xs sm:text-sm font-semibold bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                  >
                    <option value="全選">全選</option>
                    {allDistributorOptions.map((d) => (
                      <option key={d} value={d}>
                        {d}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* 查詢與下載 EXCEL 按鍵 */}
              <div className="pt-2 flex flex-wrap items-center justify-end gap-3 border-t border-slate-100">
                <button
                  type="button"
                  onClick={handleRunQuery}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs sm:text-sm font-bold shadow-sm transition"
                >
                  <Search className="w-4 h-4" />
                  <span>查詢</span>
                </button>

                <button
                  type="button"
                  onClick={handleDownloadExcel}
                  className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs sm:text-sm font-bold shadow-sm transition"
                >
                  <Download className="w-4 h-4" />
                  <span>下載EXCEL</span>
                </button>
              </div>
            </div>

            {/* 查詢結果表格 */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
              <div className="px-5 py-3.5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
                <div className="text-sm font-bold text-slate-800">
                  查詢結果明細（共 {queryResultRows.length} 筆）
                </div>
                <div className="text-xs text-slate-500">
                  總實際箱數：
                  <strong className="text-teal-700 font-mono ml-1">
                    {queryResultRows.reduce((s, r) => s + r.actualBoxes, 0)} 箱
                  </strong>
                  <span className="mx-2">|</span>
                  總運費：
                  <strong className="text-amber-700 font-mono ml-1">
                    {queryResultRows.reduce((s, r) => s + r.freight, 0).toLocaleString()} 元
                  </strong>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-xs sm:text-sm border-collapse min-w-[1250px]">
                  <thead>
                    <tr className="bg-slate-800 text-white">
                      <th className="px-3 py-3 text-center font-bold border-r border-slate-700">
                        配送日 / 月份
                      </th>
                      <th className="px-3 py-3 text-center font-bold border-r border-slate-700">
                        進貨日
                      </th>
                      <th className="px-3 py-3 text-center font-bold border-r border-slate-700">
                        倉別
                      </th>
                      <th className="px-3 py-3 text-center font-bold border-r border-slate-700">
                        路線
                      </th>
                      <th className="px-3 py-3 text-center font-bold border-r border-slate-700">
                        項目(車型)
                      </th>
                      <th className="px-3 py-3 text-center font-bold border-r border-slate-700">
                        車牌 / 運務士
                      </th>
                      <th className="px-3 py-3 text-center font-bold border-r border-slate-700">
                        配送商
                      </th>
                      <th className="px-3 py-3 text-center font-bold border-r border-slate-700">
                        車型箱數
                      </th>
                      <th className="px-3 py-3 text-center font-bold border-r border-slate-700">
                        實際箱數
                      </th>
                      <th className="px-3 py-3 text-center font-bold border-r border-slate-700">
                        裝載率
                      </th>
                      <th className="px-3 py-3 text-center font-bold border-r border-slate-700">
                        首店 ～ 末店
                      </th>
                      <th className="px-3 py-3 text-center font-bold border-r border-slate-700">
                        作業工時
                      </th>
                      <th className="px-3 py-3 text-center font-bold border-r border-slate-700">
                        合計工時
                      </th>
                      <th className="px-3 py-3 text-center font-bold">運費</th>
                    </tr>
                  </thead>

                  <tbody className="divide-y divide-slate-200">
                    {queryResultRows.length === 0 ? (
                      <tr>
                        <td colSpan={14} className="py-10 text-center text-slate-400">
                          查無符合條件的配送資料
                        </td>
                      </tr>
                    ) : (
                      queryResultRows.map((row) => (
                        <tr key={row.id} className="hover:bg-slate-50">
                          <td className="px-3 py-2.5 text-center font-mono font-semibold border-r border-slate-100">
                            {row.periodLabel}
                          </td>
                          <td className="px-3 py-2.5 text-center font-mono text-slate-600 border-r border-slate-100">
                            {row.receiveLabel}
                          </td>
                          <td className="px-3 py-2.5 text-center font-bold border-r border-slate-100">
                            {row.warehouse}
                          </td>
                          <td className="px-3 py-2.5 text-center font-mono border-r border-slate-100">
                            {row.routeNo}
                          </td>
                          <td className="px-3 py-2.5 text-center border-r border-slate-100">
                            <span
                              className={`px-2 py-0.5 rounded-md text-xs font-bold ${
                                row.vehicleType === '常溫車'
                                  ? 'bg-amber-50 text-amber-800'
                                  : 'bg-sky-50 text-sky-800'
                              }`}
                            >
                              {row.vehicleType}
                            </span>
                          </td>
                          <td className="px-3 py-2.5 text-center font-mono text-xs text-slate-600 border-r border-slate-100">
                            {row.plate} {row.driver !== '-' ? `(${row.driver})` : ''}
                          </td>
                          <td className="px-3 py-2.5 text-center font-semibold border-r border-slate-100">
                            {row.distributor}
                          </td>
                          <td className="px-3 py-2.5 text-center font-mono border-r border-slate-100">
                            {row.capacity}
                          </td>
                          <td className="px-3 py-2.5 text-center font-mono font-bold text-teal-700 border-r border-slate-100">
                            {row.actualBoxes}
                          </td>
                          <td className="px-3 py-2.5 text-center font-mono border-r border-slate-100">
                            {row.loadRateStr}
                          </td>
                          <td className="px-3 py-2.5 text-center font-mono text-xs border-r border-slate-100">
                            {row.firstStoreTime} ~ {row.lastStoreTime}
                          </td>
                          <td className="px-3 py-2.5 text-center font-mono border-r border-slate-100">
                            {row.workDurationStr}
                          </td>
                          <td className="px-3 py-2.5 text-center font-mono font-bold text-teal-800 bg-teal-50/40 border-r border-slate-100">
                            {row.totalDurationStr}
                          </td>
                          <td className="px-3 py-2.5 text-center font-mono font-bold text-amber-800 bg-amber-50/30">
                            {row.freight.toLocaleString()} 元
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            {/* 照片與簽名查詢 */}
            <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
              <div className="px-5 py-3.5 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
                <div className="text-sm font-bold text-slate-800">
                  照片與簽名查詢（照片 {shownMediaPhotos.length} 張・簽名 {shownMediaSigs.length} 份）
                  {mediaQuery.loading && <span className="ml-2 text-xs text-amber-600">載入中…</span>}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    value={mediaStoreFilter}
                    onChange={(e) => setMediaStoreFilter(e.target.value)}
                    className="px-3 py-2 rounded-xl border border-slate-300 text-xs font-semibold bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
                  >
                    <option value="">全部門市</option>
                    {mediaStoreOptions.map((n) => (
                      <option key={n} value={n}>
                        {n}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={shownMediaPhotos.length === 0}
                    onClick={() => downloadAllMedia(shownMediaPhotos, 'photos')}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:bg-slate-300 text-white text-xs font-bold"
                  >
                    <Download className="w-4 h-4" />
                    <span>下載全部照片</span>
                  </button>
                  <button
                    type="button"
                    disabled={shownMediaSigs.length === 0}
                    onClick={() => downloadAllMedia(shownMediaSigs, 'signatures')}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:bg-slate-300 text-white text-xs font-bold"
                  >
                    <Download className="w-4 h-4" />
                    <span>下載全部簽名</span>
                  </button>
                </div>
              </div>

              <div className="p-5 space-y-6">
                {mediaQuery.capped && (
                  <div className="px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800 font-semibold">
                    資料量較多，每類最多顯示最近 200 筆，請縮小日期區間查詢。
                  </div>
                )}

                <div>
                  <div className="text-sm font-extrabold text-slate-700 mb-2">運務士拍照</div>
                  {shownMediaPhotos.length === 0 ? (
                    <div className="py-6 text-center text-sm text-slate-400 border border-dashed border-slate-300 rounded-xl">
                      查無符合條件的照片
                    </div>
                  ) : (
                    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 xl:grid-cols-6 gap-3">
                      {shownMediaPhotos.map((p) => {
                        const fileName = photoFileName(p);
                        return (
                          <div key={p.id} className="rounded-xl overflow-hidden border border-slate-200 bg-white">
                            <button
                              type="button"
                              className="block w-full"
                              onClick={() =>
                                setViewPhoto({
                                  dataUrl: p.dataUrl,
                                  label: `${formatSlashDate(p.dateStr)} ${p.warehouse} ${p.vehicleType} 路線${p.routeNo} ${p.storeName || '未指定門市'} ${formatClock(p.createdAt)}`,
                                  fileName
                                })
                              }
                            >
                              <img src={p.dataUrl} alt="配送照片" className="w-full h-32 object-cover" />
                            </button>
                            <div className="p-2 space-y-1">
                              <div className="text-xs font-extrabold text-teal-800">
                                {p.storeName || '（未指定門市）'}
                              </div>
                              <div className="text-[11px] font-bold text-slate-700">
                                {formatSlashDate(p.dateStr)} {formatClock(p.createdAt)}
                              </div>
                              <div className="text-[11px] text-slate-500">
                                {p.warehouse}・{p.vehicleType}・路線{p.routeNo}
                                {p.plate ? `・${p.plate}` : ''}
                                {p.driver ? `（${p.driver}）` : ''}
                              </div>
                              <button
                                type="button"
                                onClick={() => downloadDataUrl(p.dataUrl, fileName)}
                                className="w-full inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg bg-emerald-50 text-emerald-700 text-xs font-bold hover:bg-emerald-100"
                              >
                                <Download className="w-3.5 h-3.5" />
                                <span>下載</span>
                              </button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                <div>
                  <div className="text-sm font-extrabold text-slate-700 mb-2">門市人員簽名</div>
                  {shownMediaSigs.length === 0 ? (
                    <div className="py-6 text-center text-sm text-slate-400 border border-dashed border-slate-300 rounded-xl">
                      查無符合條件的簽名
                    </div>
                  ) : (
                    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 gap-3">
                      {shownMediaSigs.map((s) => (
                        <div key={s.id} className="rounded-xl overflow-hidden border border-slate-200 bg-white">
                          <div className="bg-white border-b border-slate-100">
                            <img src={s.dataUrl} alt="簽名" className="w-full h-24 object-contain" />
                          </div>
                          <div className="p-2 space-y-1">
                            <div className="text-xs font-extrabold text-slate-800">{s.storeName || '（門市）'}</div>
                            <div className="text-[11px] text-slate-500">
                              {formatSlashDate(s.dateStr)} {formatClock(s.signedAt)}・{s.warehouse}・路線{s.routeNo}
                              {s.signerName ? `・${s.signerName}` : ''}
                            </div>
                            <button
                              type="button"
                              onClick={() =>
                                downloadDataUrl(s.dataUrl, `${s.dateStr}_${s.warehouse}_${s.storeName || '門市'}_簽名.png`)
                              }
                              className="w-full inline-flex items-center justify-center gap-1 px-2 py-1 rounded-lg bg-emerald-50 text-emerald-700 text-xs font-bold hover:bg-emerald-100"
                            >
                              <Download className="w-3.5 h-3.5" />
                              <span>下載</span>
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </section>
        )}
      </div>

      {/* 照片放大檢視 */}
      {viewPhoto && (
        <div
          className="fixed inset-0 z-[60] bg-slate-900/80 flex flex-col items-center justify-center p-3"
          onClick={() => setViewPhoto(null)}
        >
          <div className="max-w-4xl w-full flex items-center justify-between text-white mb-2" onClick={(e) => e.stopPropagation()}>
            <span className="text-sm font-bold">{viewPhoto.label}</span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => downloadDataUrl(viewPhoto.dataUrl, viewPhoto.fileName)}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 text-xs font-bold"
              >
                <Download className="w-4 h-4" />
                <span>下載</span>
              </button>
              <button type="button" onClick={() => setViewPhoto(null)} className="p-1.5 rounded-lg bg-white/20">
                <X className="w-5 h-5" />
              </button>
            </div>
          </div>
          <img
            src={viewPhoto.dataUrl}
            alt="放大檢視"
            className="max-w-full max-h-[82vh] object-contain rounded-xl bg-white"
            onClick={(e) => e.stopPropagation()}
          />
        </div>
      )}

      {/* 門市簽名板 */}
      {signTarget && (
        <SignaturePadModal
          storeName={signTarget.store.name}
          onSave={handleSaveSignature}
          onClose={() => setSignTarget(null)}
        />
      )}

      {/* ============================================================ */}
      {/* 彈出視窗一：車輛參數與配送排程設定（分成 大樹、佑全、正光 三分頁，含運費欄位） */}
      {/* ============================================================ */}
      {showSettingsModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-start justify-center p-4 pt-20 sm:pt-24 overflow-y-auto">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl max-w-5xl w-full overflow-hidden mb-10">
            {/* 視窗標題列 */}
            <div className="px-6 py-4 bg-slate-800 text-white flex items-center justify-between">
              <div className="flex items-center gap-2 font-bold text-sm sm:text-base">
                <Settings className="w-4 h-4 text-teal-400" />
                <span>車輛參數與配送排程設定（支援多人雲端同步）</span>
              </div>
              <button
                type="button"
                onClick={() => setShowSettingsModal(false)}
                className="inline-flex items-center gap-1 text-xs sm:text-sm text-slate-300 hover:text-white transition"
              >
                <span>關閉</span>
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* 三倉切換分頁：大樹、佑全、正光 */}
            <div className="px-6 py-3.5 bg-slate-100 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <span className="text-xs font-bold text-slate-600">選擇設定倉別：</span>
                <div className="inline-flex bg-white p-1 rounded-xl border border-slate-200 shadow-sm">
                  {WAREHOUSES.map((wh) => (
                    <button
                      key={wh}
                      type="button"
                      onClick={() => setSettingsModalTab(wh)}
                      className={`px-4 py-1.5 rounded-lg text-xs sm:text-sm font-bold transition ${
                        settingsModalTab === wh
                          ? 'bg-teal-600 text-white shadow-sm'
                          : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      {wh}
                    </button>
                  ))}
                </div>
              </div>

              <span className="text-xs text-slate-500">
                目前編輯：<strong className="text-teal-700">{settingsModalTab}</strong>
                （儲存後自動帶入三分頁設定內容）
              </span>
            </div>

            {/* 設定主體內容 */}
            <div className="p-6 space-y-6 max-h-[68vh] overflow-y-auto">
              {/* 區塊 1：常溫車設定（總裝載數右方包含運費格子） */}
              <div className="rounded-2xl border border-amber-200 bg-amber-50/40 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-sm font-extrabold text-amber-900">
                    <Truck className="w-4 h-4 text-amber-600" />
                    <span>常溫車設定（{settingsModalTab}）</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => addDraftVehicle(settingsModalTab, 'normalVehicles')}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-600 text-white text-xs font-bold transition"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>新增常溫車</span>
                  </button>
                </div>

                {(currentModalCfg.normalVehicles || []).length === 0 ? (
                  <div className="text-xs text-slate-400 py-3 text-center bg-white/70 rounded-xl border border-dashed border-amber-200">
                    尚無常溫車資料，請點選右上角「＋新增常溫車」
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {(currentModalCfg.normalVehicles || []).map((v) => (
                      <div
                        key={v.id}
                        className="grid grid-cols-1 sm:grid-cols-11 gap-2.5 items-end bg-white/90 p-3 rounded-xl border border-amber-100"
                      >
                        <div className="sm:col-span-2">
                          <label className="block text-xs font-semibold text-slate-600 mb-1">
                            常溫車牌
                          </label>
                          <input
                            type="text"
                            value={v.plate}
                            onChange={(e) =>
                              updateDraftVehicleField(
                                settingsModalTab,
                                'normalVehicles',
                                v.id,
                                'plate',
                                e.target.value
                              )
                            }
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono font-bold bg-white"
                          />
                        </div>

                        <div className="sm:col-span-2">
                          <label className="block text-xs font-semibold text-slate-600 mb-1">
                            運務士
                          </label>
                          <input
                            type="text"
                            value={v.driver}
                            onChange={(e) =>
                              updateDraftVehicleField(
                                settingsModalTab,
                                'normalVehicles',
                                v.id,
                                'driver',
                                e.target.value
                              )
                            }
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-semibold bg-white"
                          />
                        </div>

                        <div className="sm:col-span-2">
                          <label className="block text-xs font-semibold text-slate-600 mb-1">
                            車型
                          </label>
                          <input
                            type="text"
                            value={v.tonnage}
                            onChange={(e) =>
                              updateDraftVehicleField(
                                settingsModalTab,
                                'normalVehicles',
                                v.id,
                                'tonnage',
                                e.target.value
                              )
                            }
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono bg-white"
                          />
                        </div>

                        <div className="sm:col-span-2">
                          <label className="block text-xs font-semibold text-slate-600 mb-1">
                            總裝載數 (箱)
                          </label>
                          <input
                            type="number"
                            min="0"
                            value={v.capacity}
                            onChange={(e) =>
                              updateDraftVehicleField(
                                settingsModalTab,
                                'normalVehicles',
                                v.id,
                                'capacity',
                                e.target.value
                              )
                            }
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono font-bold bg-white"
                          />
                        </div>

                        <div className="sm:col-span-2">
                          <label className="block text-xs font-semibold text-slate-600 mb-1">
                            運費 (元/台)
                          </label>
                          <input
                            type="number"
                            min="0"
                            step="100"
                            value={v.freight ?? ''}
                            onChange={(e) =>
                              updateDraftVehicleField(
                                settingsModalTab,
                                'normalVehicles',
                                v.id,
                                'freight',
                                e.target.value
                              )
                            }
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono font-bold bg-white"
                          />
                        </div>

                        <div className="sm:col-span-1 flex justify-end">
                          <button
                            type="button"
                            onClick={() =>
                              removeDraftVehicle(settingsModalTab, 'normalVehicles', v.id)
                            }
                            title="刪除此常溫車設定"
                            className="flex items-center justify-center gap-1 w-full sm:w-auto px-2.5 py-2 rounded-lg border border-rose-200 text-rose-600 hover:bg-rose-50 text-xs font-semibold transition"
                          >
                            <Trash2 className="w-4 h-4" />
                            <span className="sm:hidden">刪除</span>
                          </button>
                        </div>
                      
                        <div className="sm:col-span-11 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                          <span className="font-semibold text-slate-600">開始日期</span>
                          <input
                            type="date"
                            value={v.startDate || ''}
                            onChange={(e) =>
                              updateDraftVehicleField(
                                settingsModalTab,
                                'normalVehicles',
                                v.id,
                                'startDate',
                                e.target.value
                              )
                            }
                            className="px-2 py-1 rounded-lg border border-slate-300 text-xs font-mono bg-white"
                          />
                          <span>空白＝一直有效；新增專車儲存時會詢問開始日期，該日之前不會出現此車路線</span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* 區塊 2：GDP車（溫控車）設定（總裝載數右方包含運費格子） */}
              <div className="rounded-2xl border border-sky-200 bg-sky-50/40 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-sm font-extrabold text-sky-900">
                    <Snowflake className="w-4 h-4 text-sky-600" />
                    <span>GDP車（溫控車）設定（{settingsModalTab}）</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => addDraftVehicle(settingsModalTab, 'gdpVehicles')}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-700 text-white text-xs font-bold transition"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>新增GDP車</span>
                  </button>
                </div>

                {(currentModalCfg.gdpVehicles || []).length === 0 ? (
                  <div className="text-xs text-slate-400 py-3 text-center bg-white/70 rounded-xl border border-dashed border-sky-200">
                    尚無 GDP 車資料，請點選右上角「＋新增GDP車」
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {(currentModalCfg.gdpVehicles || []).map((v) => (
                      <div
                        key={v.id}
                        className="grid grid-cols-1 sm:grid-cols-11 gap-2.5 items-end bg-white/90 p-3 rounded-xl border border-sky-100"
                      >
                        <div className="sm:col-span-2">
                          <label className="block text-xs font-semibold text-slate-600 mb-1">
                            GDP車牌
                          </label>
                          <input
                            type="text"
                            value={v.plate}
                            onChange={(e) =>
                              updateDraftVehicleField(
                                settingsModalTab,
                                'gdpVehicles',
                                v.id,
                                'plate',
                                e.target.value
                              )
                            }
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono font-bold bg-white"
                          />
                        </div>

                        <div className="sm:col-span-2">
                          <label className="block text-xs font-semibold text-slate-600 mb-1">
                            運務士
                          </label>
                          <input
                            type="text"
                            value={v.driver}
                            onChange={(e) =>
                              updateDraftVehicleField(
                                settingsModalTab,
                                'gdpVehicles',
                                v.id,
                                'driver',
                                e.target.value
                              )
                            }
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-semibold bg-white"
                          />
                        </div>

                        <div className="sm:col-span-2">
                          <label className="block text-xs font-semibold text-slate-600 mb-1">
                            車型
                          </label>
                          <input
                            type="text"
                            value={v.tonnage}
                            onChange={(e) =>
                              updateDraftVehicleField(
                                settingsModalTab,
                                'gdpVehicles',
                                v.id,
                                'tonnage',
                                e.target.value
                              )
                            }
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono bg-white"
                          />
                        </div>

                        <div className="sm:col-span-2">
                          <label className="block text-xs font-semibold text-slate-600 mb-1">
                            總裝載數 (箱)
                          </label>
                          <input
                            type="number"
                            min="0"
                            value={v.capacity}
                            onChange={(e) =>
                              updateDraftVehicleField(
                                settingsModalTab,
                                'gdpVehicles',
                                v.id,
                                'capacity',
                                e.target.value
                              )
                            }
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono font-bold bg-white"
                          />
                        </div>

                        <div className="sm:col-span-2">
                          <label className="block text-xs font-semibold text-slate-600 mb-1">
                            運費 (元/台)
                          </label>
                          <input
                            type="number"
                            min="0"
                            step="100"
                            value={v.freight ?? ''}
                            onChange={(e) =>
                              updateDraftVehicleField(
                                settingsModalTab,
                                'gdpVehicles',
                                v.id,
                                'freight',
                                e.target.value
                              )
                            }
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono font-bold bg-white"
                          />
                        </div>

                        <div className="sm:col-span-1 flex justify-end">
                          <button
                            type="button"
                            onClick={() =>
                              removeDraftVehicle(settingsModalTab, 'gdpVehicles', v.id)
                            }
                            title="刪除此GDP車設定"
                            className="flex items-center justify-center gap-1 w-full sm:w-auto px-2.5 py-2 rounded-lg border border-rose-200 text-rose-600 hover:bg-rose-50 text-xs font-semibold transition"
                          >
                            <Trash2 className="w-4 h-4" />
                            <span className="sm:hidden">刪除</span>
                          </button>
                        </div>
                      
                        <div className="sm:col-span-11 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                          <span className="font-semibold text-slate-600">開始日期</span>
                          <input
                            type="date"
                            value={v.startDate || ''}
                            onChange={(e) =>
                              updateDraftVehicleField(
                                settingsModalTab,
                                'gdpVehicles',
                                v.id,
                                'startDate',
                                e.target.value
                              )
                            }
                            className="px-2 py-1 rounded-lg border border-slate-300 text-xs font-mono bg-white"
                          />
                          <span>空白＝一直有效；新增專車儲存時會詢問開始日期，該日之前不會出現此車路線</span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* 區塊 3：配送內容排程店名與預設參數（支援新增與刪除） */}
              <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-4 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-sm font-extrabold text-slate-800">
                    配送內容排程店名與預設參數（以頓號或逗號分隔）
                  </div>
                  <button
                    type="button"
                    onClick={() => addDraftScheduleRule(settingsModalTab)}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold transition"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>新增排程欄位</span>
                  </button>
                </div>

                <div className="space-y-3">
                  {(currentModalCfg.scheduleRules || []).map((rule) => {
                    const parsedStores = parseStoreListText(rule.storesText);
                    return (
                      <div
                        key={rule.id}
                        className="bg-white p-3.5 rounded-xl border border-slate-200 space-y-2.5"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <input
                              type="text"
                              placeholder="排程名稱（例：常溫週一三五）"
                              value={rule.label}
                              onChange={(e) =>
                                updateDraftScheduleRule(
                                  settingsModalTab,
                                  rule.id,
                                  'label',
                                  e.target.value
                                )
                              }
                              className="px-2.5 py-1 rounded-lg border border-slate-300 text-xs font-bold text-slate-800 w-48"
                            />

                            <select
                              value={rule.vehicleType}
                              onChange={(e) =>
                                updateDraftScheduleRule(
                                  settingsModalTab,
                                  rule.id,
                                  'vehicleType',
                                  e.target.value
                                )
                              }
                              className="px-2.5 py-1 rounded-lg border border-slate-300 text-xs font-bold text-slate-700"
                            >
                              <option value="常溫車">常溫車</option>
                              <option value="GDP溫控車">GDP溫控車</option>
                            </select>

                            <div className="inline-flex items-center gap-1">
                              <span className="text-xs text-slate-400 mr-0.5">星期</span>
                              {WEEKDAY_LABELS.map((wd) => {
                                const active = (rule.days || []).includes(wd.day);
                                return (
                                  <button
                                    key={wd.day}
                                    type="button"
                                    onClick={() =>
                                      toggleDraftScheduleDay(settingsModalTab, rule.id, wd.day)
                                    }
                                    className={`w-6 h-6 rounded text-xs font-bold transition ${
                                      active
                                        ? 'bg-teal-600 text-white'
                                        : 'bg-slate-100 text-slate-400 hover:bg-slate-200'
                                    }`}
                                  >
                                    {wd.short}
                                  </button>
                                );
                              })}
                            </div>
                          </div>

                          <button
                            type="button"
                            onClick={() => removeDraftScheduleRule(settingsModalTab, rule.id)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-rose-200 text-rose-600 hover:bg-rose-50 text-xs font-semibold transition"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                            <span>刪除</span>
                          </button>
                        </div>

                        <input
                          type="text"
                          placeholder="請輸入藥局店名，多間請以頓號「、」或逗號分隔"
                          value={rule.storesText}
                          onChange={(e) =>
                            updateDraftScheduleRule(
                              settingsModalTab,
                              rule.id,
                              'storesText',
                              e.target.value
                            )
                          }
                          className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs sm:text-sm"
                        />

                        {parsedStores.length > 0 && (
                          <div className="flex flex-wrap gap-1.5 pt-0.5">
                            {parsedStores.map((stName) => (
                              <span
                                key={stName}
                                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-slate-100 border border-slate-200 text-xs text-slate-700"
                              >
                                <span>{stName}</span>
                                <button
                                  type="button"
                                  onClick={() =>
                                    removeSingleStoreFromRule(settingsModalTab, rule.id, stName)
                                  }
                                  className="text-slate-400 hover:text-rose-600"
                                  title="刪除此藥局"
                                >
                                  ×
                                </button>
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>

                {/* 配送商清單 ＋ 預設疊貨與下貨工時 */}
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-2">
                  <div className="bg-white p-3 rounded-xl border border-slate-200 space-y-2">
                    <label className="block text-xs font-bold text-slate-700">
                      配送商選單設定（{settingsModalTab}）
                    </label>
                    <div className="flex items-center gap-1.5">
                      <input
                        type="text"
                        placeholder="新增配送商名稱"
                        value={newDistributorInputs[settingsModalTab] || ''}
                        onChange={(e) =>
                          setNewDistributorInputs((prev) => ({
                            ...prev,
                            [settingsModalTab]: e.target.value
                          }))
                        }
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') {
                            e.preventDefault();
                            addDraftDistributor(settingsModalTab);
                          }
                        }}
                        className="flex-1 px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs"
                      />
                      <button
                        type="button"
                        onClick={() => addDraftDistributor(settingsModalTab)}
                        className="px-2.5 py-1.5 rounded-lg bg-slate-800 text-white text-xs font-bold hover:bg-slate-900"
                      >
                        新增
                      </button>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {(currentModalCfg.distributors || []).map((d) => (
                        <span
                          key={d}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-teal-50 border border-teal-200 text-xs font-semibold text-teal-800"
                        >
                          <span>{d}</span>
                          <button
                            type="button"
                            onClick={() => removeDraftDistributor(settingsModalTab, d)}
                            className="text-teal-500 hover:text-rose-600"
                          >
                            ×
                          </button>
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="bg-white p-3 rounded-xl border border-slate-200">
                    <label className="block text-xs font-bold text-slate-700 mb-1.5">
                      預設疊貨工時
                    </label>
                    <input
                      type="text"
                      placeholder="例 00:30"
                      value={currentModalCfg.defaultStacking ?? ''}
                      onChange={(e) =>
                        updateDraftWarehouse(settingsModalTab, (cfg) => ({
                          ...cfg,
                          defaultStacking: e.target.value
                        }))
                      }
                      onBlur={(e) =>
                        updateDraftWarehouse(settingsModalTab, (cfg) => ({
                          ...cfg,
                          defaultStacking: normalizeTimeInput(e.target.value)
                        }))
                      }
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono"
                    />
                  </div>

                  <div className="bg-white p-3 rounded-xl border border-slate-200">
                    <label className="block text-xs font-bold text-slate-700 mb-1.5">
                      預設下貨工時
                    </label>
                    <input
                      type="text"
                      placeholder="例 00:30"
                      value={currentModalCfg.defaultUnloading ?? ''}
                      onChange={(e) =>
                        updateDraftWarehouse(settingsModalTab, (cfg) => ({
                          ...cfg,
                          defaultUnloading: e.target.value
                        }))
                      }
                      onBlur={(e) =>
                        updateDraftWarehouse(settingsModalTab, (cfg) => ({
                          ...cfg,
                          defaultUnloading: normalizeTimeInput(e.target.value)
                        }))
                      }
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono"
                    />
                  </div>
                </div>

                {/* 門市座標（精準里程用） */}
                <div className="bg-white p-3 rounded-xl border border-indigo-200 space-y-1.5">
                  <label className="block text-xs font-bold text-slate-700">
                    門市座標（選填・提升實際里程精準度）
                  </label>
                  <p className="text-[11px] text-slate-500">
                    每行一間，格式「店名=緯度,經度」，例：01彰南=24.0817,120.5387（可在 Google 地圖對店面按右鍵複製座標）。
                    未填的店以內建鄉鎮座標計算；大樹、佑全的店名若不在內建清單，請務必在此填座標，里程才算得出來。
                  </p>
                  <textarea
                    rows={4}
                    value={currentModalCfg.storeCoords ?? ''}
                    onChange={(e) =>
                      updateDraftWarehouse(settingsModalTab, (cfg) => ({
                        ...cfg,
                        storeCoords: e.target.value
                      }))
                    }
                    placeholder={'01彰南=24.0817,120.5387\n05鹿港=24.0570,120.4350'}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs font-mono"
                  />
                </div>
              </div>
            </div>

            {/* 視窗底部操作列 */}
            <div className="px-6 py-4 bg-slate-50 border-t border-slate-200 flex flex-wrap items-center justify-between gap-3">
              <button
                type="button"
                onClick={() => {
                  const resetTarget =
                    settingsModalTab === '正光'
                      ? createZhengguangDefaultConfig()
                      : createBlankWarehouseConfig(settingsModalTab === '大樹' ? 'ds' : 'yq');
                  setDraftConfigs((prev) => ({
                    ...prev,
                    [settingsModalTab]: resetTarget
                  }));
                }}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-100 text-xs font-bold text-slate-600 transition"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>重設「{settingsModalTab}」為初始狀態</span>
              </button>

              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => setShowSettingsModal(false)}
                  className="px-4 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-100 text-xs sm:text-sm font-bold text-slate-600 transition"
                >
                  取消
                </button>
                <button
                  type="button"
                  onClick={requestSaveWarehouseConfigs}
                  className="px-5 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs sm:text-sm font-bold shadow-sm transition"
                >
                  儲存並雲端同步
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* 新增專車：詢問開始日期 */}
      {newVehicleDialog && (
        <div className="fixed inset-0 z-[70] bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-lg overflow-hidden">
            <div className="px-6 py-4 bg-slate-800 text-white font-bold text-base flex items-center gap-2">
              <Calendar className="w-4 h-4 text-teal-300" />
              <span>新增專車：請選擇開始日期</span>
            </div>
            <div className="p-6 space-y-4">
              <p className="text-sm text-slate-600">
                新增的專車將從所選日期開始出車並計算，該日期之前的資料不受影響。
              </p>
              {newVehicleDialog.items.map((it) => (
                <div key={it.id} className="p-3 rounded-xl border border-slate-200 bg-slate-50 space-y-2">
                  <div className="text-sm font-extrabold text-slate-800">
                    {it.wh}・{it.label}・{it.plate || '（未填車牌）'}
                    {it.driver ? `（${it.driver}）` : ''}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold text-slate-600">開始日期</span>
                    <input
                      type="date"
                      value={it.startDate}
                      onChange={(e) =>
                        setNewVehicleDialog((d) => ({
                          items: d.items.map((x) =>
                            x.id === it.id ? { ...x, startDate: e.target.value } : x
                          )
                        }))
                      }
                      className="px-3 py-2 rounded-lg border-2 border-slate-300 text-sm font-mono font-bold bg-white focus:outline-none focus:border-teal-500"
                    />
                  </div>
                </div>
              ))}
            </div>
            <div className="px-6 py-4 bg-slate-50 border-t border-slate-200 flex items-center justify-end gap-2.5">
              <button
                type="button"
                onClick={() => setNewVehicleDialog(null)}
                className="px-4 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-100 text-sm font-bold text-slate-600"
              >
                取消
              </button>
              <button
                type="button"
                onClick={confirmNewVehicleDates}
                className="px-5 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-sm font-bold shadow-sm"
              >
                確認並儲存
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ============================================================ */}
      {/* 彈出視窗二：手動修改「配送彙整表」18 個欄位標題 */}
      {/* ============================================================ */}
      {showHeaderModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-start justify-center p-4 pt-20 sm:pt-24 overflow-y-auto">
          <div className="bg-white rounded-2xl border border-slate-200 shadow-xl max-w-2xl w-full overflow-hidden mb-10">
            <div className="px-6 py-4 bg-slate-800 text-white flex items-center justify-between">
              <div className="flex items-center gap-2 font-bold text-sm sm:text-base">
                <Edit3 className="w-4 h-4 text-teal-400" />
                <span>手動修改「配送彙整表」欄位標題</span>
              </div>
              <button
                type="button"
                onClick={() => setShowHeaderModal(false)}
                className="text-slate-300 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-6 grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3.5 max-h-[65vh] overflow-y-auto">
              {SUMMARY_HEADER_KEYS.map((colKey, idx) => (
                <div key={colKey}>
                  <label className="block text-xs font-semibold text-slate-500 mb-1">
                    欄位 {idx + 1}（預設：{DEFAULT_SUMMARY_HEADERS[colKey]}）
                  </label>
                  <input
                    type="text"
                    value={draftHeaders[colKey] ?? ''}
                    onChange={(e) =>
                      setDraftHeaders((prev) => ({
                        ...prev,
                        [colKey]: e.target.value
                      }))
                    }
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs sm:text-sm font-bold text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
              ))}
            </div>

            <div className="px-6 py-4 bg-slate-50 border-t border-slate-200 flex items-center justify-between">
              <button
                type="button"
                onClick={() => setDraftHeaders({ ...DEFAULT_SUMMARY_HEADERS })}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-xl border border-slate-300 bg-white hover:bg-slate-100 text-xs font-bold text-slate-600"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>還原預設標題</span>
              </button>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setShowHeaderModal(false)}
                  className="px-4 py-2 rounded-xl border border-slate-300 bg-white text-xs sm:text-sm font-bold text-slate-600"
                >
                  取消
                </button>
                <button
                  type="button"
                  onClick={handleSaveHeaders}
                  className="px-5 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs sm:text-sm font-bold shadow-sm"
                >
                  儲存標題
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
// End of PharmaDeliveryApp
