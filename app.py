# -*- coding: utf-8 -*-
# 醫藥配送彙整表 - 多人即時雲端同步系統 (Python Streamlit 單一檔案完整版)

import base64
import copy
import io
import json
import math
import os
import re
import sqlite3
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
import requests
import streamlit as st
import streamlit.components.v1 as components

try:
    from pypdf import PdfReader
except Exception:
    PdfReader = None

# ==========================================
# 常數與預設資料定義
# ==========================================
TZ_TAIPEI = ZoneInfo("Asia/Taipei")
WAREHOUSES = ["大樹", "佑全", "正光"]
BASE_DISTRIBUTORS = ["創新", "峻富", "華碩"]
LOGIN_IDENTITIES = ["日翊", "正光", "大樹", "佑全"]
ADMIN_IDENTITY = "日翊"
ADMIN_PASSWORD = "888"
VEHICLE_PASSWORD_BASE = {
    "正光": {"normal": 111, "gdp": 211},
    "大樹": {"normal": 311, "gdp": 411},
    "佑全": {"normal": 511, "gdp": 611},
}
CN_NUM = ["一", "二", "三", "四", "五", "六", "七", "八", "九"]
WEEKDAY_MAP = ["週日", "週一", "週二", "週三", "週四", "週五", "週六"]

DEFAULT_SUMMARY_HEADERS = {
    "routeNo": "路線",
    "vehicleType": "車型",
    "distributor": "配送商",
    "capacity": "車型箱數",
    "actualBoxes": "實際箱數",
    "loadRate": "裝載率",
    "firstStoreTime": "首店時間",
    "lastStoreTime": "末店時間",
    "workDuration": "作業工時",
    "stackingDuration": "疊貨工時",
    "toFirstStoreDuration": "至第一店時間",
    "toXiushuiDuration": "至秀水時間",
    "xiushuiToFirstDuration": "秀水至第一店時間",
    "returnDaduDuration": "返回大肚倉",
    "unloadingDuration": "下貨工時",
    "totalDuration": "合計工時",
    "mileage": "里程",
    "freight": "運費",
}
SUMMARY_HEADER_KEYS = list(DEFAULT_SUMMARY_HEADERS.keys())

LOCATION_NODES = {
    "DADU": {"label": "大肚倉", "lat": 24.1502, "lng": 120.5435, "keywords": ["大肚倉", "大肚"]},
    "XIUSHUI": {"label": "正光秀水", "lat": 24.0615, "lng": 120.4945, "keywords": ["正光秀水", "秀水"]},
    "S01": {"label": "01彰南", "lat": 24.0853, "lng": 120.5621, "keywords": ["01彰南", "彰南"]},
    "S02": {"label": "02中正", "lat": 24.0835, "lng": 120.5432, "keywords": ["02中正", "中正"]},
    "S03": {"label": "03民族", "lat": 24.0754, "lng": 120.5413, "keywords": ["03民族", "民族"]},
    "S05": {"label": "05鹿港", "lat": 24.0598, "lng": 120.4368, "keywords": ["05鹿港", "鹿港"]},
    "S06": {"label": "06溪湖", "lat": 23.9602, "lng": 120.4789, "keywords": ["06溪湖", "溪湖"]},
    "S07": {"label": "07員林", "lat": 23.9615, "lng": 120.5819, "keywords": ["07員林", "員林"]},
    "S08": {"label": "08烏日", "lat": 24.1079, "lng": 120.6248, "keywords": ["08烏日", "烏日"]},
    "S10": {"label": "10文武", "lat": 24.0499, "lng": 120.4391, "keywords": ["10文武", "文武"]},
    "GAOGONG": {"label": "高工", "lat": 24.1145, "lng": 120.6632, "keywords": ["高工"]},
    "HEMEI": {"label": "和美", "lat": 24.1112, "lng": 120.4961, "keywords": ["和美"]},
    "SHENGANG": {"label": "伸港", "lat": 24.1469, "lng": 120.4855, "keywords": ["伸港"]},
    "HUATAN": {"label": "花壇", "lat": 24.0251, "lng": 120.5382, "keywords": ["花壇"]},
    "DACUN": {"label": "大村", "lat": 23.9936, "lng": 120.5665, "keywords": ["大村"]},
    "PUXIN": {"label": "埔心", "lat": 23.9531, "lng": 120.5418, "keywords": ["埔心"]},
    "YONGJING": {"label": "永靖", "lat": 23.9248, "lng": 120.5474, "keywords": ["永靖"]},
    "SHETOU": {"label": "社頭", "lat": 23.8975, "lng": 120.5885, "keywords": ["社頭"]},
    "TIANZHONG": {"label": "田中", "lat": 23.8588, "lng": 120.5866, "keywords": ["田中"]},
    "BEIDOU": {"label": "北斗", "lat": 23.8715, "lng": 120.5256, "keywords": ["北斗"]},
    "ERLIN": {"label": "二林", "lat": 23.9001, "lng": 120.3698, "keywords": ["二林"]},
    "SHALU": {"label": "沙鹿", "lat": 24.2335, "lng": 120.5661, "keywords": ["沙鹿"]},
    "LONGJING": {"label": "龍井", "lat": 24.1932, "lng": 120.5458, "keywords": ["龍井"]},
    "WUQI": {"label": "梧棲", "lat": 24.2549, "lng": 120.5315, "keywords": ["梧棲"]},
    "QINGSHUI": {"label": "清水", "lat": 24.2685, "lng": 120.5748, "keywords": ["清水"]},
    "DALI": {"label": "大里", "lat": 24.0994, "lng": 120.6778, "keywords": ["大里"]},
    "TAIPING": {"label": "太平", "lat": 24.1265, "lng": 120.7154, "keywords": ["太平"]},
    "WUFENG": {"label": "霧峰", "lat": 24.0618, "lng": 120.7002, "keywords": ["霧峰"]},
    "NANTUN": {"label": "南屯", "lat": 24.1388, "lng": 120.6401, "keywords": ["南屯"]},
    "XITUN": {"label": "西屯", "lat": 24.1652, "lng": 120.6358, "keywords": ["西屯"]},
    "BEITUN": {"label": "北屯", "lat": 24.1821, "lng": 120.6865, "keywords": ["北屯"]},
    "FENGYUAN": {"label": "豐原", "lat": 24.2518, "lng": 120.7185, "keywords": ["豐原"]},
}

FREIGHT_IMPORT_DATA = [
    ("2026-10-16", 2, 2500), ("2026-10-19", 2, 2500), ("2026-10-20", 2, 2500), ("2026-10-22", 1, 2500),
    ("2026-10-27", 1, 2500), ("2026-10-28", 2, 2500), ("2026-10-29", 2, 2500), ("2026-10-30", 2, 2500),
    ("2026-11-02", 1, 2500), ("2026-11-03", 2, 2500), ("2026-11-05", 2, 2500), ("2026-11-06", 1, 2500),
    ("2026-11-09", 2, 2500), ("2026-11-10", 2, 2500), ("2026-11-11", 2, 2500), ("2026-11-12", 2, 2500),
    ("2026-11-13", 2, 2500), ("2026-11-14", 1, 2500), ("2026-11-16", 2, 2500), ("2026-11-17", 2, 2500),
    ("2026-11-18", 2, 2500), ("2026-11-19", 2, 2500), ("2026-11-21", 2, 3000), ("2026-11-23", 2, 2500),
    ("2026-11-24", 2, 2500), ("2026-11-25", 2, 2500), ("2026-11-26", 2, 2500), ("2026-11-27", 2, 2500),
    ("2026-11-28", 1, 2500), ("2026-11-30", 2, 2500), ("2026-12-01", 2, 2500), ("2026-12-02", 2, 2500),
    ("2026-12-03", 2, 2500), ("2026-12-04", 2, 2500), ("2026-12-05", 1, 2500),
    ("2026-12-08", 2, 2500), ("2026-12-09", 2, 2500), ("2026-12-10", 2, 2500),
]
FREIGHT_IMPORT_MAP = {d: {"trips": t, "unitPrice": p} for d, t, p in FREIGHT_IMPORT_DATA}

HISTORY_TIME_DATA = {
    "2026-11-27": {"常溫車": {"d": "12:16"}, "GDP溫控車": {"d": "11:50", "x": "12:50"}},
    "2026-11-28": {"常溫車": {"d": "12:00", "r": "14:56"}},
    "2026-11-30": {"常溫車": {"d": "12:45", "r": "15:04"}, "GDP溫控車": {"d": "11:55", "x": "12:53", "r": "16:38"}},
    "2026-12-01": {"常溫車": {"d": "12:35", "r": "15:40"}, "GDP溫控車": {"d": "12:08", "x": "12:54", "r": "16:30"}},
    "2026-12-02": {"常溫車": {"d": "12:25", "r": "14:30"}, "GDP溫控車": {"d": "12:10", "x": "12:58", "r": "17:09"}},
    "2026-12-03": {"常溫車": {"d": "12:30", "r": "15:23"}, "GDP溫控車": {"d": "12:10", "x": "12:45", "r": "16:16"}},
    "2026-12-04": {"常溫車": {"d": "12:32", "r": "14:35"}, "GDP溫控車": {"d": "12:04", "x": "12:56", "r": "16:21"}},
    "2026-12-05": {"常溫車": {"d": "11:55", "r": "14:31"}},
    "2026-12-07": {"常溫車": {"d": "12:56", "r": "15:03"}, "GDP溫控車": {"d": "11:30", "x": "12:30", "r": "15:55"}},
    "2026-12-08": {"常溫車": {"d": "12:28", "r": "15:10"}, "GDP溫控車": {"d": "11:40", "x": "12:18", "r": "15:30"}},
    "2026-12-10": {"常溫車": {"d": "12:19", "r": "15:22"}, "GDP溫控車": {"d": "11:37", "a": "12:31", "x": "12:42", "r": "16:20"}},
    "2026-12-11": {"常溫車": {"d": "12:37", "r": "14:47"}, "GDP溫控車": {"d": "11:39", "a": "12:17", "x": "12:30", "r": "16:04"}},
    "2026-12-12": {"常溫車": {"d": "12:02", "r": "14:55"}},
}

HISTORY_IMPORT_DATA = [
    {"p": "A-01", "d": "2026-10-16", "k": "實出", "v": "常溫車", "s": [["03民族", 10, 21, 6, 2, None, "回收無資料", ""], ["02中正", 20, 17, 2, 1, None, "回收無資料", ""], ["01彰南", 11, 14, 2, 8, None, "其他不確定、回收無資料", ""], ["08烏日", 9, 27, 1, 2, None, "回收無資料", ""]]},
    {"p": "A-02", "d": "2026-10-19", "k": "實出", "v": "常溫車", "s": [["05鹿港", 21, 35, 6, 2, 7, "回收不確定", ""], ["10文武", 13, 59, 8, 1, 5, "回收不確定", ""], ["06溪湖", 14, 40, 3, 1, 4, "回收不確定", ""], ["07員林", 12, 7, 3, 0, 5, "回收不確定", ""]]},
    {"p": "A-03", "d": "2026-10-20", "k": "實出", "v": "常溫車", "s": [["03民族", 10, 53, 4, 0, 1, "", ""], ["02中正", 12, 49, 6, 0, 4, "回收不確定", ""], ["01彰南", 12, 41, 5, 0, 4, "回收不確定", ""], ["08烏日", 12, 37, 5, 1, 6, "回收不確定", ""]]},
    {"p": "A-04", "d": "2026-10-22", "k": "實出", "v": "常溫車", "s": [["05鹿港", 10, 19, 4, 0, 4, "", ""], ["10文武", 5, 14, 1, 0, 3, "回收不確定", ""], ["06溪湖", 5, 15, 2, 0, 13, "回收不確定", ""], ["07員林", 6, 11, 4, 1, 7, "回收不確定", ""]]},
    {"p": "A-05", "d": "2026-10-27", "k": "實出", "v": "常溫車", "s": [["03民族", 8, 9, 5, 0, 5, "回收不確定", ""], ["02中正", 15, 7, 5, 1, 5, "回收不確定", ""], ["01彰南", 9, 8, 5, 1, 4, "回收不確定", ""], ["08烏日", 5, 5, 2, 1, 9, "回收不確定", ""]]},
    {"p": "A-06", "d": "2026-10-28", "k": "實出", "v": "常溫車", "s": [["05鹿港", 16, 2, 5, 0, 5, "回收不確定", ""], ["10文武", 10, 2, 6, 0, 1, "回收不確定", ""], ["06溪湖", 7, 5, 4, 1, 7, "回收不確定", ""], ["07員林", 10, 10, 1, 2, 10, "回收不確定", ""]]},
    {"p": "A-08", "d": "2026-10-29", "k": "實出", "v": "常溫車", "s": [["03民族", 5, 25, 6, 0, 3, "回收不確定", ""], ["02中正", 10, 29, 3, 0, 2, "回收不確定", ""], ["01彰南", 8, 29, 2, 1, 5, "回收不確定", ""], ["08烏日", 6, 23, 4, 3, 3, "回收不確定", ""]]},
    {"p": "A-10", "d": "2026-10-30", "k": "實出", "v": "常溫車", "s": [["05鹿港", 6, 21, 6, 0, 2, "回收不確定", ""], ["10文武", 6, 32, 3, 0, 1, "回收不確定", ""], ["06溪湖", 5, 23, 4, 1, 4, "回收不確定", ""], ["07員林", 3, 33, 1, 0, 1, "回收不確定", ""]]},
    {"p": "A-11", "d": "2026-11-02", "k": "實出", "v": "常溫車", "s": [["05鹿港", 18, 10, 0, 0, 3, "回收不確定", ""], ["10文武", 13, 19, 1, 0, 2, "回收不確定", ""], ["06溪湖", 11, 7, 0, 1, 3, "回收不確定", ""], ["07員林", 14, 6, 0, 1, 3, "回收不確定", ""]]},
    {"p": "A-12", "d": "2026-11-03", "k": "實出", "v": "常溫車", "s": [["03民族", 13, 17, 2, 0, 6, "回收不確定", ""], ["02中正", 28, 23, 1, 1, 2, "回收不確定", ""], ["01彰南", 14, 17, 1, 0, 2, "回收不確定", ""], ["08烏日", 14, 28, 4, 3, 4, "回收不確定", ""]]},
    {"p": "A-13", "d": "2026-11-05", "k": "實出", "v": "常溫車", "s": [["05鹿港", 16, 24, 2, 1, 1, "回收不確定", ""], ["10文武", 10, 24, 4, 0, 0, "", ""], ["06溪湖", 14, 22, 3, 1, 0, "", ""], ["07員林", 13, 6, 4, 0, 2, "回收不確定", ""]]},
    {"p": "A-14", "d": "2026-11-06", "k": "實出", "v": "常溫車", "s": [["03民族", 14, 4, 2, 1, 3, "回收不確定", ""], ["02中正", 17, 31, 2, 1, 2, "回收不確定", ""], ["01彰南", 12, 12, 1, 1, 0, "", ""], ["08烏日", 9, 12, 0, 0, 2, "回收不確定", ""]]},
    {"p": "A-15", "d": "2026-11-09", "k": "應出代", "v": "常溫車", "s": [["03民族", 5, 9, 0, 0, 0, "應出代", ""], ["02中正", 6, 17, 0, 0, 0, "", ""], ["01彰南", 5, 15, 0, 0, 0, "", ""], ["08烏日", 4, 15, 0, 0, 0, "", ""]]},
    {"p": "A-16", "d": "2026-11-09", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 4, 0, 3, 0, 0, "", ""], ["10文武", 3, 0, 0, 0, 0, "", ""], ["06溪湖", 3, 0, 0, 0, 1, "", ""], ["07員林", 2, 0, 2, 0, 0, "", ""], ["03民族", 2, 0, 0, 1, 1, "", ""], ["02中正", 4, 0, 1, 0, 3, "回收不確定", ""], ["01彰南", 2, 0, 0, 0, 0, "", ""], ["08烏日", 2, 0, 0, 0, 0, "", ""]]},
    {"p": "A-17", "d": "2026-11-10", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 2, 0, 2, 0, 0, "", ""], ["10文武", 1, 0, 0, 0, 0, "", ""], ["06溪湖", 1, 0, 0, 0, 0, "", ""], ["07員林", 1, 0, 1, 0, 2, "", ""], ["03民族", 1, 0, 0, 0, 0, "", ""], ["02中正", 2, 0, 0, 1, 1, "", ""], ["01彰南", 1, 0, 0, 1, 0, "", ""], ["08烏日", 1, 0, 1, 1, 1, "", ""]]},
    {"p": "A-18", "d": "2026-11-10", "k": "實出", "v": "常溫車", "s": [["05鹿港", 11, 27, 0, 1, 0, "", ""], ["10文武", 6, 42, 0, 0, 0, "", ""], ["06溪湖", 7, 16, 0, 0, 0, "", ""], ["07員林", 7, 15, 0, 0, 0, "", ""]]},
    {"p": "A-19", "d": "2026-11-11", "k": "應出代", "v": "常溫車", "s": [["03民族", 4, 3, 0, 0, 0, "", ""], ["02中正", 4, 17, 0, 0, 0, "", ""], ["01彰南", 3, 5, 0, 0, 0, "", ""], ["08烏日", 3, 8, 0, 0, 0, "", ""]]},
    {"p": "A-20", "d": "2026-11-11", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 2, 0, 2, 0, 0, "", ""], ["10文武", 1, 0, 1, 0, 0, "", ""], ["06溪湖", 1, 0, 1, 0, 0, "", ""], ["07員林", 2, 0, 0, 0, 0, "", ""], ["03民族", 1, 0, 1, 0, 0, "", ""], ["02中正", 2, 0, 0, 0, 0, "", ""], ["01彰南", 2, 0, 0, 0, 0, "", ""], ["08烏日", 1, 0, 0, 0, 0, "", ""]]},
    {"p": "A-21", "d": "2026-11-12", "k": "應出代", "v": "常溫車", "s": [["05鹿港", 8, 8, 0, 0, 0, "", ""], ["10文武", 6, 9, 0, 0, 0, "", ""], ["06溪湖", 6, 15, 0, 0, 0, "", ""], ["07員林", 5, 9, 0, 0, 0, "", ""]]},
    {"p": "A-22", "d": "2026-11-12", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 2, 1, 0, 0, 0, "", ""], ["10文武", 1, 1, 0, 0, 0, "", ""], ["06溪湖", 1, 0, 0, 0, 0, "", ""], ["07員林", 2, 0, 0, 0, 0, "", ""], ["03民族", 1, 0, 0, 0, 1, "", ""], ["02中正", 3, 1, 0, 0, 0, "", ""], ["01彰南", 2, 0, 0, 0, 0, "", ""], ["08烏日", 1, 1, 0, 1, 0, "", ""]]},
    {"p": "A-23", "d": "2026-11-13", "k": "應出代", "v": "常溫車", "s": [["03民族", 6, 11, 0, 0, 0, "", ""], ["02中正", 8, 12, 0, 0, 0, "", ""], ["01彰南", 6, 15, 0, 0, 0, "", ""], ["08烏日", 4, 18, 0, 0, 0, "", ""]]},
    {"p": "A-24", "d": "2026-11-13", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 1, 1, 0, 0, 1, "", ""], ["10文武", 1, 1, 0, 0, 1, "", ""], ["06溪湖", 1, 0, 0, 0, 0, "", ""], ["07員林", 1, 0, 0, 0, 0, "", ""], ["03民族", 1, 0, 0, 0, 1, "", ""], ["02中正", 3, 0, 0, 0, 2, "", ""], ["01彰南", 2, 0, 0, 0, 0, "", ""], ["08烏日", 1, 0, 0, 0, 0, "", ""]]},
    {"p": "A-25", "d": "2026-11-14", "k": "應出代", "v": "常溫車", "s": [["05鹿港", 6, 16, 1, 0, 0, "", ""], ["10文武", 4, 8, 0, 0, 0, "", ""], ["06溪湖", 3, 8, 1, 0, 0, "", ""], ["07員林", 3, 11, 0, 0, 0, "", ""]]},
    {"p": "A-26", "d": "2026-11-16", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 6, 0, 0, 0, 0, "", ""], ["10文武", 3, 0, 0, 0, 0, "", ""], ["06溪湖", 3, 1, 0, 0, 0, "", ""], ["07員林", 4, 0, 0, 0, 0, "", ""], ["03民族", 2, 0, 0, 0, 0, "", ""], ["02中正", 3, 0, 0, 0, 1, "", ""], ["01彰南", 3, 0, 0, 0, 0, "", ""], ["08烏日", 2, 0, 0, 0, 0, "", ""]]},
    {"p": "A-27", "d": "2026-11-16", "k": "應出代", "v": "常溫車", "s": [["03民族", 6, 12, 0, 0, 0, "", ""], ["02中正", 10, 12, 0, 0, 0, "", ""], ["01彰南", 7, 16, 0, 0, 0, "", ""], ["08烏日", 5, 13, 0, 0, 0, "", ""]]},
    {"p": "A-28", "d": "2026-11-17", "k": "應出代", "v": "常溫車", "s": [["05鹿港", 6, 22, 0, 0, 0, "", ""], ["10文武", 7, 19, 0, 0, 0, "", ""], ["06溪湖", 7, 13, 0, 0, 0, "", ""], ["07員林", 3, 13, 1, 0, 0, "", ""]]},
    {"p": "A-29", "d": "2026-11-17", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 2, 0, 0, 0, 0, "", ""], ["10文武", 1, 0, 0, 0, 0, "", ""], ["06溪湖", 1, 0, 0, 0, 0, "", ""], ["07員林", 1, 0, 0, 0, 0, "", ""], ["03民族", 1, 0, 0, 0, 1, "", ""], ["02中正", 2, 0, 0, 0, 0, "", ""], ["01彰南", 1, 0, 0, 0, 0, "", ""], ["08烏日", 1, 0, 0, 0, 0, "", ""]]},
    {"p": "A-30", "d": "2026-11-18", "k": "應出代", "v": "常溫車", "s": [["03民族", 4, 5, 0, 0, 0, "", ""], ["02中正", 6, 3, 0, 0, 0, "", ""], ["01彰南", 4, 6, 0, 0, 0, "", ""], ["08烏日", 4, 9, 0, 0, 0, "", ""]]},
    {"p": "A-31", "d": "2026-11-18", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 2, 0, 0, 0, 0, "", ""], ["10文武", 1, 0, 0, 0, 0, "", ""], ["06溪湖", 1, 0, 0, 0, 0, "", ""], ["07員林", 1, 0, 0, 0, 1, "", ""], ["03民族", 1, 0, 0, 0, 0, "", ""], ["02中正", 2, 0, 0, 0, 0, "", ""], ["01彰南", 1, 0, 0, 0, 0, "", ""], ["08烏日", 1, 0, 0, 0, 0, "", ""]]},
    {"p": "A-32", "d": "2026-11-19", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 2, 0, 0, 0, 0, "", ""], ["10文武", 1, 0, 0, 0, 0, "", ""], ["06溪湖", 1, 0, 0, 0, 0, "", ""], ["07員林", 1, 0, 0, 0, 0, "", ""], ["03民族", 1, 0, 0, 0, 0, "", ""], ["02中正", 1, 0, 0, 0, 0, "", ""], ["01彰南", 1, 0, 0, 0, 0, "", ""], ["08烏日", 1, 0, 0, 0, 0, "", ""]]},
    {"p": "A-33", "d": "2026-11-19", "k": "應出代", "v": "常溫車", "s": [["05鹿港", 6, 8, 0, 0, 0, "", ""], ["10文武", 5, 6, 0, 0, 0, "", ""], ["06溪湖", 4, 22, 0, 0, 0, "", ""], ["07員林", 5, 14, 0, 0, 0, "", ""]]},
    {"p": "A-34", "d": "2026-11-21", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 3, 0, 0, 0, 0, "", ""], ["10文武", 2, 0, 0, 0, 0, "", ""], ["06溪湖", 2, 0, 0, 0, 0, "", ""], ["07員林", 5, 10, 0, 0, 0, "", ""], ["03民族", 2, 0, 0, 0, 0, "", ""], ["02中正", 4, 0, 0, 0, 0, "", ""], ["01彰南", 3, 0, 0, 0, 0, "", ""], ["08烏日", 2, 0, 0, 0, 0, "", ""]]},
    {"p": "A-35", "d": "2026-11-21", "k": "應出代", "v": "常溫車", "s": [["05鹿港", 6, 9, 0, 0, 0, "", ""], ["10文武", 5, 3, 0, 0, 0, "", ""], ["06溪湖", 5, 7, 0, 0, 0, "", ""], ["07員林", 4, 10, 0, 0, 0, "", ""], ["03民族", 6, 9, 0, 0, 0, "", ""], ["02中正", 8, 17, 0, 0, 0, "", ""], ["01彰南", 6, 9, 0, 0, 0, "", ""], ["08烏日", 4, 3, 0, 0, 0, "", ""]]},
    {"p": "A-36", "d": "2026-11-23", "k": "應出代", "v": "常溫車", "s": [["03民族", 4, 12, 0, 0, 0, "", ""], ["02中正", 5, 4, 0, 0, 0, "", ""], ["01彰南", 3, 9, 0, 0, 0, "", ""], ["08烏日", 2, 8, 0, 0, 0, "", ""]]},
    {"p": "A-37", "d": "2026-11-23", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 2, 0, 0, 0, 0, "", ""], ["10文武", 1, 0, 0, 0, 0, "", ""], ["06溪湖", 2, 0, 0, 0, 0, "", ""], ["07員林", 1, 0, 0, 0, 0, "", ""], ["03民族", 1, 0, 0, 0, 0, "", ""], ["02中正", 3, 0, 0, 0, 0, "", ""], ["01彰南", 1, 0, 0, 0, 0, "", ""], ["08烏日", 1, 0, 0, 0, 0, "", ""]]},
    {"p": "A-38", "d": "2026-11-24", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 2, 0, 0, 0, 0, "", ""], ["10文武", 1, 0, 0, 0, 0, "", ""], ["06溪湖", 1, 0, 0, 0, 0, "", ""], ["07員林", 1, 0, 0, 0, 0, "", ""], ["03民族", 1, 0, 0, 0, 0, "", ""], ["01彰南", 2, 0, 0, 0, 0, "", ""], ["08烏日", 1, 0, 0, 0, 0, "", ""]]},
    {"p": "A-39", "d": "2026-11-24", "k": "應出代", "v": "常溫車", "s": [["05鹿港", 7, 11, 0, 0, 0, "", ""], ["10文武", 4, 13, 0, 0, 0, "", ""], ["06溪湖", 6, 14, 0, 0, 0, "", ""], ["07員林", 3, 16, 0, 0, 0, "", ""]]},
    {"p": "A-40", "d": "2026-11-25", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 1, 0, 0, 0, 0, "", ""], ["10文武", 1, 0, 0, 0, 0, "", ""], ["06溪湖", 1, 0, 0, 0, 0, "", ""], ["07員林", 1, 0, 0, 0, 0, "", ""], ["03民族", 1, 0, 0, 0, 0, "", ""], ["02中正", 3, 0, 0, 0, 0, "", ""], ["01彰南", 2, 0, 0, 0, 0, "", ""], ["08烏日", 1, 0, 0, 0, 0, "", ""]]},
    {"p": "A-41", "d": "2026-11-25", "k": "應出代", "v": "常溫車", "s": [["03民族", 3, 11, 0, 0, 0, "", ""], ["02中正", 6, 8, 0, 0, 0, "", ""], ["01彰南", 4, 5, 0, 0, 0, "", ""], ["08烏日", 3, 6, 0, 0, 0, "", ""]]},
    {"p": "B-1", "d": "2026-11-26", "k": "實出", "v": "常溫車", "s": [["05鹿港", 7, 6, 0, 0, 0, "", ""], ["10文武", 7, 11, 0, 0, 0, "", ""], ["06溪湖", 5, 5, 0, 0, 0, "", ""], ["07員林", 3, 2, 0, 0, 0, "", "14:38"]]},
    {"p": "B-2", "d": "2026-11-26", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 1, 0, 0, 0, 0, "", ""], ["10文武", 2, 0, 0, 0, 0, "", ""], ["06溪湖", 1, 0, 0, 0, 0, "", ""], ["07員林", 1, 1, 0, 0, 0, "", "14:40"], ["03民族", 1, 0, 0, 0, 0, "", "15:17"], ["01彰南", 1, 0, 0, 0, 0, "", "15:33"], ["08烏日", 1, 0, 0, 0, 0, "", "16:00"]]},
    {"p": "C-1", "d": "2026-11-27", "k": "實出", "v": "常溫車", "s": [["03民族", 5, 7, 0, 0, 0, "", "12:54"], ["02中正", 6, 8, 0, 0, 0, "", "13:13"], ["01彰南", 5, 5, 0, 0, 0, "", "13:26"], ["08烏日", 3, 2, 0, 0, 0, "", "13:45"]]},
    {"p": "C-2", "d": "2026-11-27", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 2, 0, 0, 0, 0, "", "13:15"], ["10文武", 1, 0, 0, 0, 0, "", "13:22"], ["06溪湖", 1, 2, 0, 0, 0, "", "13:53"], ["07員林", 1, 0, 0, 0, 0, "", "14:35"], ["03民族", 1, 0, 0, 0, 0, "", "15:17"], ["02中正", 3, 0, 0, 0, 0, "", "15:31"], ["01彰南", 1, 0, 0, 0, 0, "", "15:48"], ["08烏日", 1, 0, 0, 0, 0, "", "16:06"]]},
    {"p": "D-1", "d": "2026-11-28", "k": "應出代", "v": "常溫車", "s": [["05鹿港", 6, 5, 0, 0, 0, "", "12:52"], ["10文武", 4, 8, 0, 0, 0, "", "13:01"], ["06溪湖", 3, 23, 0, 0, 0, "", "13:31"], ["07員林", 4, 5, 0, 0, 0, "", "14:05"]]},
    {"p": "E-1", "d": "2026-11-30", "k": "應出代", "v": "常溫車", "s": [["03民族", 4, 11, 0, 0, 0, "", "13:23"], ["02中正", 8, 8, 0, 0, 0, "", "13:40"], ["01彰南", 4, 14, 0, 0, 0, "", "13:55"], ["08烏日", 3, 8, 0, 0, 0, "", "14:15"]]},
    {"p": "E-2", "d": "2026-11-30", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 3, 0, 0, 0, 0, "", "13:17"], ["10文武", 1, 0, 0, 0, 0, "", "13:26"], ["06溪湖", 2, 0, 0, 0, 0, "", "13:56"], ["07員林", 3, 0, 0, 0, 0, "", "14:39"], ["03民族", 1, 0, 0, 0, 0, "", "15:12"], ["02中正", 4, 0, 0, 0, 0, "", "15:25"], ["01彰南", 2, 0, 0, 0, 0, "", "15:41"], ["08烏日", 1, 0, 0, 0, 0, "", "16:07"]]},
    {"p": "F-1", "d": "2026-12-01", "k": "應出代", "v": "常溫車", "s": [["05鹿港", 7, 17, 0, 0, 0, "", "13:22"], ["10文武", 4, 18, 0, 0, 0, "", "13:33"], ["06溪湖", 3, 18, 0, 0, 0, "", "14:08"], ["07員林", 4, 19, 0, 0, 0, "", "14:43"]]},
    {"p": "F-2", "d": "2026-12-01", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 1, 0, 0, 0, 0, "", "13:15"], ["10文武", 1, 0, 0, 0, 0, "", "13:22"], ["06溪湖", 1, 0, 0, 0, 0, "", "13:49"], ["07員林", 2, 0, 0, 0, 0, "", "14:30"], ["03民族", 1, 0, 0, 0, 0, "", "15:09"], ["01彰南", 1, 0, 0, 0, 0, "", "15:30"], ["08烏日", 1, 0, 0, 0, 0, "", "15:48"]]},
    {"p": "G-1", "d": "2026-12-02", "k": "應出代", "v": "常溫車", "s": [["03民族", 4, 13, 0, 0, 0, "", "13:10"], ["02中正", 5, 14, 0, 0, 0, "", "13:26"], ["01彰南", 3, 5, 0, 0, 0, "", "13:40"], ["08烏日", 3, 8, 0, 0, 0, "", "14:02"]]},
    {"p": "G-2", "d": "2026-12-02", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 1, 0, 0, 0, 0, "", "13:15"], ["10文武", 1, 0, 0, 0, 0, "", "13:15"], ["06溪湖", 1, 0, 0, 0, 0, "", "14:00"], ["07員林", 1, 0, 0, 0, 0, "", "15:00"], ["03民族", 1, 0, 0, 0, 0, "", "15:37"], ["02中正", 2, 0, 0, 0, 0, "", "15:57"], ["01彰南", 1, 0, 0, 0, 0, "", "16:08"], ["08烏日", 1, 0, 0, 0, 0, "", "16:25"]]},
    {"p": "H-1", "d": "2026-12-03", "k": "應出代", "v": "常溫車", "s": [["05鹿港", 6, 8, 0, 0, 0, "", "13:09"], ["10文武", 3, 2, 0, 0, 0, "", "13:15"], ["06溪湖", 4, 11, 0, 0, 0, "", "13:46"], ["07員林", 6, 5, 0, 0, 0, "", "14:17"]]},
    {"p": "H-2", "d": "2026-12-03", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 1, 0, 0, 0, 0, "", "13:00"], ["10文武", 1, 0, 0, 0, 0, "", "13:08"], ["06溪湖", 1, 0, 0, 0, 0, "", "13:34"], ["07員林", 1, 2, 0, 0, 0, "", "14:19"], ["03民族", 1, 1, 0, 0, 0, "", "14:58"], ["01彰南", 1, 0, 0, 0, 0, "", "15:16"], ["08烏日", 1, 1, 0, 0, 0, "", "15:45"]]},
    {"p": "I-1", "d": "2026-12-04", "k": "應出代", "v": "常溫車", "s": [["03民族", 5, 11, 0, 0, 0, "", "13:12"], ["02中正", 6, 11, 0, 0, 0, "", "13:34"], ["01彰南", 4, 5, 0, 0, 0, "", "13:48"], ["08烏日", 4, 3, 0, 0, 0, "", "14:06"]]},
    {"p": "I-2", "d": "2026-12-04", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 3, 2, 0, 0, 0, "", "13:09"], ["10文武", 1, 0, 0, 0, 0, "", "13:16"], ["06溪湖", 1, 0, 0, 0, 0, "", "13:45"], ["07員林", 1, 0, 0, 0, 0, "", "14:20"], ["03民族", 1, 0, 0, 0, 0, "", "15:10"], ["02中正", 2, 1, 0, 0, 0, "", "15:20"], ["01彰南", 2, 0, 0, 0, 0, "", "15:35"], ["08烏日", 1, 0, 0, 0, 0, "", "15:55"]]},
    {"p": "J-1", "d": "2026-12-05", "k": "應出代", "v": "常溫車", "s": [["05鹿港", 6, 5, 0, 0, 0, "", "12:35"], ["10文武", 7, 6, 0, 0, 0, "", "12:43"], ["06溪湖", 5, 15, 0, 0, 0, "", "13:12"], ["07員林", 6, 2, 0, 0, 0, "", "13:41"]]},
    {"p": "J-2", "d": "2026-12-07", "k": "應出代", "v": "常溫車", "s": [["03民族", 5, 7, 0, 0, 0, "", "13:39"], ["02中正", 7, 13, 0, 0, 0, "", "13:58"], ["01彰南", 5, 7, 0, 0, 0, "", "14:11"], ["08烏日", 5, 7, 0, 0, 0, "", "14:33"]]},
    {"p": "J-3", "d": "2026-12-07", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 4, 0, 0, 0, 0, "", "12:49"], ["10文武", 2, 0, 0, 0, 0, "", "12:58"], ["06溪湖", 2, 0, 0, 0, 0, "", "13:30"], ["07員林", 3, 1, 0, 0, 0, "", "14:00"], ["03民族", 2, 0, 0, 0, 0, "", "14:39"], ["02中正", 4, 3, 0, 0, 0, "", "14:50"], ["01彰南", 2, 0, 0, 0, 0, "", "15:05"], ["08烏日", 2, 0, 0, 0, 0, "", "15:25"]]},
    {"p": "K-1", "d": "2026-12-08", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 2, 0, 0, 0, 0, "", "12:36"], ["10文武", 1, 0, 0, 0, 0, "", "12:46"], ["06溪湖", 1, 0, 0, 0, 0, "", "13:15"], ["07員林", 1, 0, 0, 0, 0, "", "13:50"], ["03民族", 1, 0, 0, 0, 0, "", "14:26"], ["01彰南", 1, 0, 0, 0, 0, "", "14:42"], ["08烏日", 1, 0, 0, 0, 0, "", "15:02"]]},
    {"p": "K-2", "d": "2026-12-08", "k": "實出", "v": "常溫車", "s": [["05鹿港", 6, 14, 0, 0, 0, "", "13:18"], ["10文武", 3, 3, 0, 0, 0, "", "13:26"], ["06溪湖", 5, 15, 0, 0, 0, "", "13:57"], ["07員林", 3, 17, 0, 0, 0, "", "14:33"]]},
    {"p": "L-1", "d": "2026-12-09", "k": "應出代", "v": "常溫車", "s": [["03民族", 2, 3, 0, 0, 0, "", ""], ["02中正", 4, 4, 0, 0, 0, "", ""], ["01彰南", 2, 5, 0, 0, 0, "", ""], ["08烏日", 2, 6, 0, 0, 0, "", ""]]},
    {"p": "L-2", "d": "2026-12-09", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 2, 0, 0, 0, 0, "", ""], ["10文武", 1, 0, 0, 0, 0, "", ""], ["06溪湖", 1, 0, 0, 0, 0, "", ""], ["07員林", 1, 0, 0, 0, 0, "", ""], ["03民族", 1, 0, 0, 0, 0, "", ""], ["02中正", 3, 0, 0, 0, 0, "", ""], ["01彰南", 1, 0, 0, 0, 0, "", ""], ["08烏日", 1, 0, 0, 0, 0, "", ""]]},
    {"p": "M-1", "d": "2026-12-10", "k": "實出", "v": "常溫車", "s": [["05鹿港", 5, 12, 0, 0, 0, "", "13:11"], ["10文武", 3, 6, 0, 0, 4, "", "13:19", 4], ["06溪湖", 4, 8, 0, 0, 0, "", "13:45"], ["07員林", 3, 18, 0, 0, 0, "", "14:21"]]},
    {"p": "M-2", "d": "2026-12-10", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 2, 0, 0, 0, 0, "", "12:58"], ["10文武", 1, 0, 0, 0, 0, "", "13:05"], ["06溪湖", 1, 0, 0, 0, 0, "", "13:29"], ["07員林", 1, 0, 0, 0, 4, "", "", 4], ["03民族", 1, 0, 0, 0, 0, "", "14:49"], ["02中正", 0, 0, 0, 0, 0, "", ""], ["01彰南", 1, 0, 0, 0, 0, "", "15:08"], ["08烏日", 1, 0, 0, 0, 0, "", "15:24"]]},
    {"p": "N-1", "d": "2026-12-11", "k": "實出", "v": "常溫車", "s": [["03民族", 5, 7, 0, 0, 4, "", "13:10", 4], ["02中正", 8, 8, 0, 0, 10, "", "13:27", 10], ["01彰南", 4, 8, 0, 0, 0, "", "13:48"], ["08烏日", 6, 17, 0, 0, 0, "", "14:13"]]},
    {"p": "N-2", "d": "2026-12-11", "k": "實出", "v": "GDP溫控車", "s": [["05鹿港", 1, 0, 1, 0, 8, "", "12:47", 8], ["10文武", 1, 0, 1, 0, 0, "", "12:56"], ["06溪湖", 1, 1, 1, 0, 5, "", "13:23", 5], ["07員林", 1, 0, 0, 0, 7, "", "14:03", 7], ["03民族", 1, 0, 1, 0, 0, "", "14:41"], ["02中正", 3, 0, 1, 0, 0, "", "14:52"], ["01彰南", 1, 0, 1, 0, 0, "", "15:06"], ["08烏日", 0, 0, 1, 0, 6, "", "15:26", 6]]},
    {"p": "O-1", "d": "2026-12-12", "k": "實出", "v": "常溫車", "s": [["05鹿港", 8, 10, 0, 0, 0, "", "12:54"], ["10文武", 6, 5, 0, 0, 8, "", "13:03", 8], ["06溪湖", 5, 17, 0, 0, 0, "", "13:31"], ["07員林", 4, 1, 0, 0, 0, "", "14:03"]]},
]


# ==========================================
# 預設倉別設定與基礎工具函式
# ==========================================
def create_zhengguang_default_config():
    return {
        "normalVehicles": [{"id": "zg_nv_1", "plate": "KPE-5600", "driver": "許恆凱", "tonnage": "3.5T", "capacity": "120", "freight": "2500", "startDate": ""}],
        "gdpVehicles": [{"id": "zg_gv_1", "plate": "KPB-1060", "driver": "周于軒", "tonnage": "3.5T", "capacity": "100", "freight": "2500", "startDate": ""}],
        "scheduleRules": [
            {"id": "zg_sr_1", "label": "常溫車（週一、三、五）藥局店名", "vehicleType": "常溫車", "days": [1, 3, 5], "storesText": "03民族、02中正、01彰南、08烏日"},
            {"id": "zg_sr_2", "label": "常溫車（週二、四、六）藥局店名", "vehicleType": "常溫車", "days": [2, 4, 6], "storesText": "05鹿港、10文武、06溪湖、07員林"},
            {"id": "zg_sr_3", "label": "GDP溫控車（週一～週五）藥局店名", "vehicleType": "GDP溫控車", "days": [1, 2, 3, 4, 5], "storesText": "05鹿港、10文武、06溪湖、07員林、03民族、02中正、01彰南、08烏日"},
        ],
        "distributors": ["創新", "峻富", "華碩"],
        "defaultStacking": "00:30",
        "defaultUnloading": "00:30",
        "storeCoords": "",
    }


def create_blank_warehouse_config(prefix="wh"):
    return {
        "normalVehicles": [{"id": f"{prefix}_nv_1", "plate": "", "driver": "", "tonnage": "", "capacity": "", "freight": "", "startDate": ""}],
        "gdpVehicles": [{"id": f"{prefix}_gv_1", "plate": "", "driver": "", "tonnage": "", "capacity": "", "freight": "", "startDate": ""}],
        "scheduleRules": [
            {"id": f"{prefix}_sr_1", "label": "常溫車排程店名", "vehicleType": "常溫車", "days": [1, 2, 3, 4, 5, 6], "storesText": ""},
            {"id": f"{prefix}_sr_2", "label": "GDP溫控車排程店名", "vehicleType": "GDP溫控車", "days": [1, 2, 3, 4, 5], "storesText": ""},
        ],
        "distributors": [],
        "defaultStacking": "00:30",
        "defaultUnloading": "00:30",
        "storeCoords": "",
    }


def create_default_warehouse_configs():
    return {
        "大樹": create_blank_warehouse_config("ds"),
        "佑全": create_blank_warehouse_config("yq"),
        "正光": create_zhengguang_default_config(),
    }


def get_today_str() -> str:
    return datetime.now(TZ_TAIPEI).strftime("%Y-%m-%d")


def get_now_hhmm() -> str:
    return datetime.now(TZ_TAIPEI).strftime("%H:%M")


def get_weekday_info(date_str: str):
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d").date()
        # 轉換成與原版 JS 一致：週日=0, 週一=1 ... 週六=6
        day_num = (dt.weekday() + 1) % 7
        return day_num, WEEKDAY_MAP[day_num]
    except Exception:
        return 1, "週一"


def normalize_time_input(raw) -> str:
    if raw is None:
        return ""
    s = str(raw).strip()
    if not s:
        return ""
    if re.fullmatch(r"\d{3,4}", s):
        padded = s.zfill(4)
        hh = min(23, int(padded[:2]))
        mm = min(59, int(padded[2:]))
        return f"{hh:02d}:{mm:02d}"
    m = re.fullmatch(r"(\d{1,2}):(\d{1,2})", s)
    if m:
        hh = min(23, int(m.group(1)))
        mm = min(59, int(m.group(2)))
        return f"{hh:02d}:{mm:02d}"
    return s


def parse_hhmm_to_minutes(s: str):
    norm = normalize_time_input(s)
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", norm)
    if not m:
        return None
    hh, mm = int(m.group(1)), int(m.group(2))
    if 0 <= hh <= 23 and 0 <= mm <= 59:
        return hh * 60 + mm
    return None


def format_minutes_to_hhmm(mins) -> str:
    if mins is None:
        return "00:00"
    safe = max(0, int(round(mins)))
    return f"{safe // 60:02d}:{safe % 60:02d}"


def calc_diff_minutes(start_str: str, end_str: str):
    s = parse_hhmm_to_minutes(start_str)
    e = parse_hhmm_to_minutes(end_str)
    if s is None or e is None:
        return None
    return (e - s) if e >= s else None


def parse_store_list_text(text: str):
    if not text:
        return []
    return [x.strip() for x in re.split(r"[、,，\n;；]+", str(text)) if x.strip()]


def safe_int(val) -> int:
    try:
        if val in (None, "", "None"):
            return 0
        return max(0, int(float(val)))
    except Exception:
        return 0


def safe_float(val) -> float:
    try:
        if val in (None, "", "None"):
            return 0.0
        return float(val)
    except Exception:
        return 0.0


# ==========================================
# 登入驗證
# ==========================================
def authenticate(identity: str, password: str):
    pwd = str(password or "").strip()
    if not identity or not pwd:
        return None
    if identity == ADMIN_IDENTITY:
        return {"role": "admin", "identity": identity, "label": "日翊（管理者）"} if pwd == ADMIN_PASSWORD else None
    base = VEHICLE_PASSWORD_BASE.get(identity)
    if not base or not re.fullmatch(r"\d{3}", pwd):
        return None
    n = int(pwd)
    if base["normal"] <= n <= base["normal"] + 8:
        idx = n - base["normal"]
        return {
            "role": "driver",
            "identity": identity,
            "warehouse": identity,
            "vehicleType": "常溫車",
            "vehicleIndex": idx,
            "label": f"{identity}・常溫第{CN_NUM[idx]}台",
        }
    if base["gdp"] <= n <= base["gdp"] + 8:
        idx = n - base["gdp"]
        return {
            "role": "driver",
            "identity": identity,
            "warehouse": identity,
            "vehicleType": "GDP溫控車",
            "vehicleIndex": idx,
            "label": f"{identity}・GDP第{CN_NUM[idx]}台",
        }
    return None


# ==========================================
# 資料儲存層（支援 Firebase Firestore 或 伺服器共用 SQLite）
# ==========================================
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pharma_delivery.db")


@st.cache_resource
def init_storage():
    """若 Streamlit Secrets 有設定 [firebase] 則連線 Firestore，否則自動啟用本地共用 SQLite"""
    firestore_db = None
    mode = "sqlite"
    try:
        if "firebase" in st.secrets:
            import firebase_admin
            from firebase_admin import credentials, firestore

            if not firebase_admin._apps:
                cred_dict = dict(st.secrets["firebase"])
                if "private_key" in cred_dict:
                    cred_dict["private_key"] = cred_dict["private_key"].replace("\\n", "\n")
                cred = credentials.Certificate(cred_dict)
                firebase_admin.initialize_app(cred)
            firestore_db = firestore.client()
            mode = "firebase"
    except Exception as e:
        print("Firebase 未啟用，改用共用 SQLite 模式:", e)

    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("CREATE TABLE IF NOT EXISTS kv_store (k TEXT PRIMARY KEY, v TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS daily_routes (date_str TEXT, warehouse TEXT, routes_json TEXT, PRIMARY KEY (date_str, warehouse))")
    conn.execute("CREATE TABLE IF NOT EXISTS media_items (id TEXT PRIMARY KEY, kind TEXT, date_str TEXT, warehouse TEXT, route_no TEXT, vehicle_type TEXT, store_name TEXT, data_b64 TEXT, created_at REAL)")
    conn.execute("CREATE TABLE IF NOT EXISTS road_km_cache (chain_key TEXT PRIMARY KEY, km REAL)")
    conn.commit()
    return {"mode": mode, "firestore": firestore_db, "sqlite": conn}


def load_global_state():
    store = init_storage()
    conn = store["sqlite"]
    configs = None
    headers = None

    if store["mode"] == "firebase" and store["firestore"]:
        try:
            doc_ref = store["firestore"].collection("pharma_app").document("shared_config").get()
            if doc_ref.exists:
                d = doc_ref.to_dict()
                configs = json.loads(d.get("warehouseConfigsJson", "null"))
                headers = json.loads(d.get("summaryHeadersJson", "null"))
        except Exception:
            pass

    if not configs:
        cur = conn.execute("SELECT v FROM kv_store WHERE k='warehouse_configs'").fetchone()
        configs = json.loads(cur[0]) if cur else create_default_warehouse_configs()
    if not headers:
        cur = conn.execute("SELECT v FROM kv_store WHERE k='summary_headers'").fetchone()
        headers = {**DEFAULT_SUMMARY_HEADERS, **(json.loads(cur[0]) if cur else {})}

    return configs, headers


def save_global_state(configs, headers):
    store = init_storage()
    conn = store["sqlite"]
    conn.execute("INSERT OR REPLACE INTO kv_store (k, v) VALUES ('warehouse_configs', ?)", (json.dumps(configs, ensure_ascii=False),))
    conn.execute("INSERT OR REPLACE INTO kv_store (k, v) VALUES ('summary_headers', ?)", (json.dumps(headers, ensure_ascii=False),))
    conn.commit()

    if store["mode"] == "firebase" and store["firestore"]:
        try:
            store["firestore"].collection("pharma_app").document("shared_config").set({
                "warehouseConfigsJson": json.dumps(configs, ensure_ascii=False),
                "summaryHeadersJson": json.dumps(headers, ensure_ascii=False),
                "updatedAt": time.time(),
            }, merge=True)
        except Exception:
            pass


def get_scheduled_stores(date_str: str, vehicle_type: str, wh_cfg: dict, prefix: str = ""):
    day_num, _ = get_weekday_info(date_str)
    rules = wh_cfg.get("scheduleRules", [])
    matched = [r for r in rules if r.get("vehicleType") == vehicle_type and day_num in r.get("days", []) and parse_store_list_text(r.get("storesText", ""))]
    if not matched:
        matched = [r for r in rules if r.get("vehicleType") == vehicle_type and parse_store_list_text(r.get("storesText", ""))][:1]
    names = []
    for r in matched:
        for n in parse_store_list_text(r.get("storesText", "")):
            if n not in names:
                names.append(n)
    if not names:
        names = ["", "", "", ""]
    return [
        {
            "id": f"st_{prefix}_{i}",
            "name": name,
            "arriveTime": "",
            "boxes": "",
            "exposedBoxes": "",
            "transferBoxes": "",
            "otherBoxes": "",
            "recycleTransfer": "",
            "recycleDoc": "",
            "recycleBasket": "",
            "recycleBoxes": "",
        }
        for i, name in enumerate(names)
    ]


def is_vehicle_configured(v: dict) -> bool:
    return any(str(v.get(k, "")).strip() for k in ("plate", "driver", "tonnage", "capacity", "freight"))


def create_default_routes(date_str: str, warehouse: str, wh_cfg: dict):
    day_num, _ = get_weekday_info(date_str)
    if day_num == 0:
        return []
    dist_list = wh_cfg.get("distributors") or []
    default_dist = dist_list[0] if dist_list else "創新"
    stacking = wh_cfg.get("defaultStacking") or "00:30"
    unloading = wh_cfg.get("defaultUnloading") or "00:30"
    hist_freight = FREIGHT_IMPORT_MAP.get(date_str) if warehouse == "正光" else None
    hist_freight_str = str(hist_freight["unitPrice"]) if hist_freight else ""

    def pick_active(v_list):
        configured = [(i, v) for i, v in enumerate(v_list or []) if is_vehicle_configured(v)]
        if not configured:
            return [(0, (v_list or [{}])[0])]
        return [(i, v) for i, v in configured if not v.get("startDate") or str(v["startDate"]) <= date_str]

    normal_list = pick_active(wh_cfg.get("normalVehicles", []))
    gdp_list = [] if (day_num == 6 or (hist_freight and hist_freight["trips"] == 1)) else pick_active(wh_cfg.get("gdpVehicles", []))

    routes = []
    seq = 1
    for v_type, v_items in [("常溫車", normal_list), ("GDP溫控車", gdp_list)]:
        for idx, _ in v_items:
            rid = f"route_{'norm' if v_type == '常溫車' else 'gdp'}_{date_str}_{warehouse}_{seq}"
            routes.append({
                "id": rid,
                "routeNo": str(seq),
                "vehicleType": v_type,
                "vehicleIndex": idx,
                "distributor": default_dist,
                "receiveDate": date_str,
                "customCapacity": "",
                "departTime": "",
                "arriveXiushui": "",
                "departXiushui": "",
                "arriveFirstStore": "",
                "returnDaduTime": "",
                "stackingDuration": stacking,
                "unloadingDuration": unloading,
                "manualOverrides": {
                    "actualBoxes": "",
                    "firstStoreTime": "",
                    "lastStoreTime": "",
                    "toFirstStoreDuration": "",
                    "toXiushuiDuration": "",
                    "xiushuiToFirstDuration": "",
                    "returnDaduDuration": "",
                    "mileage": "",
                    "freight": hist_freight_str,
                    "manualOverload": False,
                },
                "stores": get_scheduled_stores(date_str, v_type, wh_cfg, f"{date_str}_{warehouse}_{seq}"),
            })
            seq += 1
    return routes


def load_daily_routes(date_str: str, warehouse: str, wh_cfg: dict):
    store = init_storage()
    conn = store["sqlite"]
    doc_id = f"{date_str}_{warehouse}"

    if store["mode"] == "firebase" and store["firestore"]:
        try:
            snap = store["firestore"].collection("pharma_daily").document(doc_id).get()
            if snap.exists:
                routes = json.loads(snap.to_dict().get("routesJson", "[]"))
                conn.execute("INSERT OR REPLACE INTO daily_routes VALUES (?, ?, ?)", (date_str, warehouse, json.dumps(routes, ensure_ascii=False)))
                conn.commit()
                return routes
        except Exception:
            pass

    cur = conn.execute("SELECT routes_json FROM daily_routes WHERE date_str=? AND warehouse=?", (date_str, warehouse)).fetchone()
    if cur:
        return json.loads(cur[0])
    return create_default_routes(date_str, warehouse, wh_cfg)


def save_daily_routes(date_str: str, warehouse: str, routes: list):
    store = init_storage()
    conn = store["sqlite"]
    payload = json.dumps(routes, ensure_ascii=False)
    conn.execute("INSERT OR REPLACE INTO daily_routes VALUES (?, ?, ?)", (date_str, warehouse, payload))
    conn.commit()

    if store["mode"] == "firebase" and store["firestore"]:
        try:
            store["firestore"].collection("pharma_daily").document(f"{date_str}_{warehouse}").set({
                "dateStr": date_str,
                "warehouse": warehouse,
                "routesJson": payload,
                "updatedAt": time.time(),
            }, merge=True)
        except Exception:
            pass


def list_saved_dates():
    store = init_storage()
    conn = store["sqlite"]
    rows = conn.execute("SELECT DISTINCT date_str FROM daily_routes").fetchall()
    dates = {r[0] for r in rows}
    if store["mode"] == "firebase" and store["firestore"]:
        try:
            for d in store["firestore"].collection("pharma_daily").stream():
                data = d.to_dict()
                if data.get("dateStr"):
                    dates.add(data["dateStr"])
        except Exception:
            pass
    return sorted(dates)


def save_media_item(kind: str, date_str: str, warehouse: str, route_no: str, vehicle_type: str, store_name: str, raw_bytes: bytes):
    store = init_storage()
    conn = store["sqlite"]
    img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    img.thumbnail((1280, 1280))
    buf = io.BytesIO()
    fmt = "PNG" if kind == "signature" else "JPEG"
    img.save(buf, format=fmt, quality=75)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    ts = time.time()
    item_id = f"sg_{date_str}_{warehouse}_{route_no}_{store_name}" if kind == "signature" else f"ph_{int(ts*1000)}"
    conn.execute(
        "INSERT OR REPLACE INTO media_items VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (item_id, kind, date_str, warehouse, str(route_no), vehicle_type, store_name, b64, ts),
    )
    conn.commit()
    if store["mode"] == "firebase" and store["firestore"]:
        try:
            store["firestore"].collection("pharma_media").document(item_id).set({
                "id": item_id, "kind": kind, "dateStr": date_str, "warehouse": warehouse,
                "routeNo": str(route_no), "vehicleType": vehicle_type, "storeName": store_name,
                "dataB64": b64, "createdAt": ts,
            })
        except Exception:
            pass


def query_media_items(start_date: str, end_date: str, warehouse: str = "全選", vehicle_type: str = "全選"):
    store = init_storage()
    conn = store["sqlite"]
    sql = "SELECT id, kind, date_str, warehouse, route_no, vehicle_type, store_name, data_b64, created_at FROM media_items WHERE date_str>=? AND date_str<=?"
    params = [start_date, end_date]
    if warehouse != "全選":
        sql += " AND warehouse=?"
        params.append(warehouse)
    if vehicle_type != "全選":
        sql += " AND vehicle_type=?"
        params.append(vehicle_type)
    sql += " ORDER BY date_str DESC, created_at DESC"
    rows = conn.execute(sql, params).fetchall()
    return [
        {"id": r[0], "kind": r[1], "dateStr": r[2], "warehouse": r[3], "routeNo": r[4], "vehicleType": r[5], "storeName": r[6], "dataB64": r[7], "createdAt": r[8]}
        for r in rows
    ]


def delete_media_item(item_id: str):
    store = init_storage()
    store["sqlite"].execute("DELETE FROM media_items WHERE id=?", (item_id,))
    store["sqlite"].commit()
    if store["mode"] == "firebase" and store["firestore"]:
        try:
            store["firestore"].collection("pharma_media").document(item_id).delete()
        except Exception:
            pass


# ==========================================
# 實際道路里程與核心指標運算
# ==========================================
def parse_store_coords_text(text: str):
    res = {}
    for line in re.split(r"[\n;；]+", str(text or "")):
        m = re.match(r"^(.+?)\s*[=＝:：]\s*(-?\d+(?:\.\d+)?)\s*[,，\s]\s*(-?\d+(?:\.\d+)?)$", line.strip())
        if m:
            lat, lng = float(m.group(2)), float(m.group(3))
            if abs(lat) <= 90 and abs(lng) <= 180:
                res[m.group(1).strip()] = {"lat": lat, "lng": lng}
    return res


def resolve_stop_node(store_name: str, wh_cfg: dict):
    name = str(store_name or "").strip()
    if not name:
        return None
    custom = parse_store_coords_text(wh_cfg.get("storeCoords", ""))
    if name in custom:
        return {"key": f"C:{name}", "label": name, **custom[name]}
    for cname, pos in custom.items():
        if len(cname) >= 2 and (cname in name or name in cname):
            return {"key": f"C:{cname}", "label": cname, **pos}
    for k, node in LOCATION_NODES.items():
        if k in ("DADU", "XIUSHUI"):
            continue
        if any(kw in name for kw in node["keywords"]):
            return {"key": k, "label": node["label"], "lat": node["lat"], "lng": node["lng"]}
    return None


def haversine_km(a, b) -> float:
    r_lat1, r_lat2 = math.radians(a["lat"]), math.radians(b["lat"])
    d_lat = math.radians(b["lat"] - a["lat"])
    d_lng = math.radians(b["lng"] - a["lng"])
    h = math.sin(d_lat / 2) ** 2 + math.cos(r_lat1) * math.cos(r_lat2) * math.sin(d_lng / 2) ** 2
    return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(h)))


def get_road_mileage(chain: list):
    if len(chain) < 2:
        return 0.0, "尚無可辨識門市路線"
    chain_key = "|".join(f"{n['lat']:.5f},{n['lng']:.5f}" for n in chain)
    labels = " → ".join(n["label"] for n in chain)
    conn = init_storage()["sqlite"]
    row = conn.execute("SELECT km FROM road_km_cache WHERE chain_key=?", (chain_key,)).fetchone()
    if row:
        km = round(float(row[0]), 1)
        return km, f"{labels}（實際道路 {km} km）"
    try:
        coords = ";".join(f"{n['lng']},{n['lat']}" for n in chain)
        resp = requests.get(f"https://router.project-osrm.org/route/v1/driving/{coords}?overview=false", timeout=3.5)
        if resp.ok:
            data = resp.json()
            meters = data.get("routes", [{}])[0].get("distance")
            if data.get("code") == "Ok" and isinstance(meters, (int, float)):
                km = round(meters / 1000.0, 1)
                conn.execute("INSERT OR REPLACE INTO road_km_cache VALUES (?, ?)", (chain_key, km))
                conn.commit()
                return km, f"{labels}（實際道路 {km} km）"
    except Exception:
        pass
    est = round(sum(haversine_km(chain[i], chain[i + 1]) for i in range(len(chain) - 1)) * 1.32, 1)
    return est, f"{labels}（估算 {est} km）"


def compute_route_metrics(route: dict, wh_cfg: dict, warehouse_name: str = ""):
    is_normal = route.get("vehicleType") == "常溫車"
    v_list = wh_cfg.get("normalVehicles" if is_normal else "gdpVehicles") or []
    v_idx = route.get("vehicleIndex", 0)
    v_meta = v_list[v_idx] if 0 <= v_idx < len(v_list) else (v_list[0] if v_list else {})
    ov = route.get("manualOverrides") or {}

    default_cap = safe_int(v_meta.get("capacity")) if str(v_meta.get("capacity", "")).strip() else (120 if is_normal else 100) if warehouse_name == "正光" else 0
    capacity = safe_int(route.get("customCapacity")) if str(route.get("customCapacity", "")).strip() else default_cap

    sum_boxes = sum_exp = sum_trf = sum_oth = sum_rec = sum_rec_t = sum_rec_d = sum_rec_b = 0
    valid_times = []
    computed_stores = []

    for st_row in route.get("stores", []):
        b1 = safe_int(st_row.get("boxes"))
        b2 = safe_int(st_row.get("exposedBoxes"))
        b3 = safe_int(st_row.get("transferBoxes"))
        b4 = safe_int(st_row.get("otherBoxes"))
        rt = safe_int(st_row.get("recycleTransfer"))
        rd = safe_int(st_row.get("recycleDoc"))
        rb = safe_int(st_row.get("recycleBasket"))
        r_legacy = safe_int(st_row.get("recycleBoxes"))
        r_total = (rt + rd + rb) if (rt + rd + rb) > 0 else r_legacy
        row_total = b1 + b2 + b3 + b4

        sum_boxes += b1
        sum_exp += b2
        sum_trf += b3
        sum_oth += b4
        sum_rec += r_total
        sum_rec_t += rt
        sum_rec_d += rd
        sum_rec_b += rb

        mins = parse_hhmm_to_minutes(st_row.get("arriveTime", ""))
        if mins is not None:
            valid_times.append((mins, normalize_time_input(st_row.get("arriveTime", ""))))
        computed_stores.append({**st_row, "rowTotal": row_total, "recycleTotal": r_total})

    stores_total = sum_boxes + sum_exp + sum_trf + sum_oth
    actual_boxes = safe_int(ov.get("actualBoxes")) if str(ov.get("actualBoxes", "")).strip() else stores_total
    load_rate_num = (actual_boxes / capacity * 100.0) if capacity > 0 else 0.0
    load_rate_str = f"{load_rate_num:.1f}%"

    valid_times.sort(key=lambda x: x[0])
    auto_first = valid_times[0][1] if valid_times else ""
    auto_last = valid_times[-1][1] if valid_times else ""

    first_store_time = ov.get("firstStoreTime") if str(ov.get("firstStoreTime", "")).strip() else (auto_first or route.get("arriveFirstStore", ""))
    last_store_time = ov.get("lastStoreTime") if str(ov.get("lastStoreTime", "")).strip() else auto_last

    work_min = calc_diff_minutes(first_store_time, last_store_time) or 0
    stacking_str = route.get("stackingDuration") or wh_cfg.get("defaultStacking") or "00:30"
    stacking_min = parse_hhmm_to_minutes(stacking_str)
    if stacking_min is None:
        stacking_min = 30

    # 至第一店 / 至秀水 / 秀水至第一店
    auto_to_first = 0
    if route.get("departTime") and route.get("arriveFirstStore"):
        d = calc_diff_minutes(route["departTime"], route["arriveFirstStore"])
        auto_to_first = d if d is not None else (parse_hhmm_to_minutes(route["arriveFirstStore"]) or 0)
    elif route.get("departTime") and first_store_time:
        auto_to_first = calc_diff_minutes(route["departTime"], first_store_time) or 0
    to_first_str = ov.get("toFirstStoreDuration") if str(ov.get("toFirstStoreDuration", "")).strip() else format_minutes_to_hhmm(auto_to_first)
    to_first_min = parse_hhmm_to_minutes(to_first_str) or 0

    auto_to_xs = 0
    if route.get("departTime") and route.get("arriveXiushui"):
        d = calc_diff_minutes(route["departTime"], route["arriveXiushui"])
        auto_to_xs = d if d is not None else (parse_hhmm_to_minutes(route["arriveXiushui"]) or 0)
    to_xs_str = ov.get("toXiushuiDuration") if str(ov.get("toXiushuiDuration", "")).strip() else format_minutes_to_hhmm(auto_to_xs)
    to_xs_min = parse_hhmm_to_minutes(to_xs_str) or 0

    auto_xs_first = 0
    target_first = route.get("arriveFirstStore") or first_store_time
    if route.get("departXiushui") and target_first:
        auto_xs_first = calc_diff_minutes(route["departXiushui"], target_first) or 0
    elif route.get("arriveXiushui") and target_first:
        auto_xs_first = calc_diff_minutes(route["arriveXiushui"], target_first) or 0
    xs_first_str = ov.get("xiushuiToFirstDuration") if str(ov.get("xiushuiToFirstDuration", "")).strip() else format_minutes_to_hhmm(auto_xs_first)
    xs_first_min = parse_hhmm_to_minutes(xs_first_str) or 0

    auto_ret_min = 0
    if route.get("returnDaduTime"):
        if last_store_time:
            d = calc_diff_minutes(last_store_time, route["returnDaduTime"])
            auto_ret_min = d if d is not None else (parse_hhmm_to_minutes(route["returnDaduTime"]) or 0)
        else:
            auto_ret_min = parse_hhmm_to_minutes(route["returnDaduTime"]) or 0
    ret_str = ov.get("returnDaduDuration") if str(ov.get("returnDaduDuration", "")).strip() else format_minutes_to_hhmm(auto_ret_min)
    ret_min = parse_hhmm_to_minutes(ret_str) or 0

    unloading_str = route.get("unloadingDuration") or wh_cfg.get("defaultUnloading") or "00:30"
    unloading_min = parse_hhmm_to_minutes(unloading_str)
    if unloading_min is None:
        unloading_min = 30

    total_min = (
        work_min + stacking_min + to_first_min + ret_min + unloading_min
        if is_normal
        else work_min + stacking_min + to_xs_min + xs_first_min + ret_min + unloading_min
    )

    # 里程
    dadu = {"key": "DADU", **LOCATION_NODES["DADU"]}
    xiushui = {"key": "XIUSHUI", **LOCATION_NODES["XIUSHUI"]}
    passes_xs = (not is_normal) and (warehouse_name == "正光" or bool(route.get("arriveXiushui")) or bool(route.get("departXiushui")))
    matched_nodes = []
    for st_row in route.get("stores", []):
        nd = resolve_stop_node(st_row.get("name", ""), wh_cfg)
        if nd and (not matched_nodes or matched_nodes[-1]["key"] != nd["key"]):
            matched_nodes.append(nd)
    chain = [dadu] + ([xiushui] if passes_xs else []) + matched_nodes + [dadu] if matched_nodes else []
    auto_km, route_desc = get_road_mileage(chain)
    mileage = safe_float(ov.get("mileage")) if str(ov.get("mileage", "")).strip() else auto_km

    # 運費
    base_freight = safe_int(v_meta.get("freight")) if str(v_meta.get("freight", "")).strip() else (2500 if warehouse_name == "正光" else 0)
    is_overload = (capacity > 0 and actual_boxes > capacity) or bool(ov.get("manualOverload"))
    overload_extra = 2500 if warehouse_name == "正光" else (base_freight if base_freight > 0 else 2500)
    auto_freight = base_freight + (overload_extra if is_overload else 0)
    freight = safe_int(ov.get("freight")) if str(ov.get("freight", "")).strip() else auto_freight

    return {
        "isNormal": is_normal,
        "vehicleMeta": v_meta,
        "capacity": capacity,
        "computedStores": computed_stores,
        "sumBoxes": sum_boxes,
        "sumExposed": sum_exp,
        "sumTransfer": sum_trf,
        "sumOther": sum_oth,
        "sumRecycle": sum_rec,
        "sumRecycleTransfer": sum_rec_t,
        "sumRecycleDoc": sum_rec_d,
        "sumRecycleBasket": sum_rec_b,
        "storesTotalBoxes": stores_total,
        "actualBoxes": actual_boxes,
        "loadRateNum": load_rate_num,
        "loadRateStr": load_rate_str,
        "firstStoreTime": first_store_time,
        "lastStoreTime": last_store_time,
        "workDurationMin": work_min,
        "workDurationStr": format_minutes_to_hhmm(work_min),
        "stackingStr": stacking_str,
        "toFirstStoreStr": to_first_str,
        "toXiushuiStr": to_xs_str,
        "xiushuiToFirstStr": xs_first_str,
        "returnDaduStr": ret_str,
        "unloadingStr": unloading_str,
        "totalDurationMin": total_min,
        "totalDurationStr": format_minutes_to_hhmm(total_min),
        "autoMileage": auto_km,
        "mileage": mileage,
        "mileageRouteDesc": route_desc,
        "isOverload": is_overload,
        "overloadExtra": overload_extra,
        "autoFreight": auto_freight,
        "freight": freight,
    }


# ==========================================
# 回報文字、回報 PNG 圖片與 Excel (.xlsx) 產生器
# ==========================================
def build_daily_report_text(date_str: str, computed_items: list) -> str:
    md = f"{date_str[5:7]}/{date_str[8:10]}"
    lines = [f"{md} 大肚運務課醫藥配送回報", "", "一、箱數／裝載"]
    for r, m in computed_items:
        lines.append(f"【{r['vehicleType']}】")
        lines.append(f"實際 {m['actualBoxes']:,} 箱／車型 {m['capacity']:,} 箱")
        lines.append(f"裝載率 {m['loadRateStr']}{'（爆量）' if m['isOverload'] else ''}")
        lines.append(f"回收：調撥 {m['sumRecycleTransfer']:,} 箱,文件 {m['sumRecycleDoc']:,} 份,空籃 {m['sumRecycleBasket']:,} 個")
    lines.append("＊回收不計入出貨箱數")

    lines.extend(["", "二、各車時間／里程"])
    for r, m in computed_items:
        dep = r.get("departTime") or "--:--"
        ret = r.get("returnDaduTime") or "--:--"
        lines.append(f"【{r['vehicleType']}】")
        lines.append(f"出發 {dep} → 返倉 {ret}")
        lines.append(f"作業 {m['workDurationStr']}｜合計 {m['totalDurationStr']}")
        lines.append(f"里程 {m['mileage']:.1f} km")

    lines.extend(["", "三、運費／單箱成本"])
    for r, m in computed_items:
        per = f"{m['freight'] / m['actualBoxes']:.1f} 元／箱" if m["actualBoxes"] > 0 else "--"
        extra = f"（含爆量加成 {m['overloadExtra']:,}）" if m["isOverload"] else ""
        lines.append(f"【{r['vehicleType']}】")
        lines.append(f"運費 {m['freight']:,} 元{extra},單箱 {per}")
    if len(computed_items) > 1:
        tot_fr = sum(m["freight"] for _, m in computed_items)
        tot_bx = sum(m["actualBoxes"] for _, m in computed_items)
        per_all = f"{tot_fr / tot_bx:.1f} 元／箱" if tot_bx > 0 else "--"
        lines.append("【合計】")
        lines.append(f"運費 {tot_fr:,} 元,單箱 {per_all}")
    lines.append("＊單箱成本＝運費÷實際箱數")
    return "\n".join(lines)


@st.cache_resource
def load_cjk_font(size: int):
    candidates = [
        "C:/Windows/Fonts/msjhbd.ttc",
        "C:/Windows/Fonts/msjh.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/tmp/NotoSansTC-Regular.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    # Linux 雲端環境自動下載繁體中文字型快取至 /tmp，避免圖片中文變方框
    tmp_font = "/tmp/NotoSansTC-Regular.ttf"
    try:
        url = "https://github.com/google/fonts/raw/main/ofl/notosanstc/NotoSansTC%5Bwght%5D.ttf"
        r = requests.get(url, timeout=10)
        if r.ok:
            with open(tmp_font, "wb") as f:
                f.write(r.content)
            return ImageFont.truetype(tmp_font, size)
    except Exception:
        pass
    return ImageFont.load_default()


def render_report_image_bytes(text: str) -> bytes:
    lines = [l.strip() for l in str(text or "").split("\n") if l.strip()]
    title = lines[0] if lines else "醫藥配送回報"
    cols_data = []
    cur_col = None
    for l in lines[1:]:
        if re.match(r"^[一二三四五六]、", l):
            cur_col = {"sec": l, "items": []}
            cols_data.append(cur_col)
        elif cur_col is not None:
            cur_col["items"].append(l)

    pad, gap, cw = 32, 24, 460
    ncols = max(1, len(cols_data))
    W = pad * 2 + ncols * cw + (ncols - 1) * gap
    H = 680
    img = Image.new("RGB", (W, H), "#f1f5f9")
    draw = ImageDraw.Draw(img)

    f_title = load_cjk_font(34)
    f_sec = load_cjk_font(26)
    f_head = load_cjk_font(24)
    f_body = load_cjk_font(21)

    draw.rectangle([0, 0, W, 96], fill="#0f766e")
    draw.text((pad, 26), title, fill="#ffffff", font=f_title)

    for idx, col in enumerate(cols_data):
        x0 = pad + idx * (cw + gap)
        y = 118
        draw.rectangle([x0, y, x0 + 8, y + 32], fill="#0f766e")
        draw.text((x0 + 18, y), col["sec"], fill="#134e4a", font=f_sec)
        y += 48
        for item in col["items"]:
            if item.startswith("【"):
                y += 8
                is_tot = "合計" in item
                draw.rounded_rectangle([x0, y, x0 + cw, y + 42], radius=10, fill="#ecfdf5" if is_tot else "#e2e8f0")
                draw.text((x0 + 14, y + 8), item.strip("【】"), fill="#047857" if is_tot else "#0f172a", font=f_head)
                y += 50
            else:
                color = "#64748b" if item.startswith("＊") else "#334155"
                draw.text((x0 + 12, y), item, fill=color, font=f_body)
                y += 34

    draw.text((W // 2 - 90, H - 40), "日翊大肚運務課", fill="#94a3b8", font=f_body)
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def build_xlsx_bytes(title: str, df: pd.DataFrame) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "查詢結果"

    ws.cell(row=1, column=1, value=title).font = Font(name="Microsoft JhengHei", size=12, bold=True)
    header_fill = PatternFill("solid", fgColor="1E293B")
    header_font = Font(name="Microsoft JhengHei", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="Microsoft JhengHei", size=11)
    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for c_idx, col_name in enumerate(df.columns, start=1):
        cell = ws.cell(row=2, column=c_idx, value=col_name)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
        ws.column_dimensions[get_column_letter(c_idx)].width = 15

    for r_idx, row in enumerate(df.itertuples(index=False), start=3):
        for c_idx, val in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.font = body_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = border

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ==========================================
# 歷史資料一鍵匯入處理
# ==========================================
def run_history_import(overwrite: bool = False):
    configs, _ = load_global_state()
    wh = "正光"
    wh_cfg = configs[wh]
    by_date = {}
    for item in HISTORY_IMPORT_DATA:
        by_date.setdefault(item["d"], []).append(item)

    imported_count = 0
    for d_str, items in sorted(by_date.items()):
        routes = load_daily_routes(d_str, wh, wh_cfg)
        used_ids = set()
        for idx, it in enumerate(items):
            vtype = it["v"]
            target = next((r for r in routes if r["vehicleType"] == vtype and r["id"] not in used_ids), None)
            has_data = target and any(safe_int(s.get("boxes")) > 0 or s.get("arriveTime") for s in target.get("stores", []))
            if has_data and not overwrite:
                used_ids.add(target["id"])
                continue
            if not target:
                target = {
                    "id": f"route_imp_{d_str}_{idx}",
                    "routeNo": str(len(routes) + 1),
                    "vehicleType": vtype,
                    "vehicleIndex": 0,
                    "distributor": "創新",
                    "receiveDate": d_str,
                    "customCapacity": "",
                    "departTime": "",
                    "arriveXiushui": "",
                    "departXiushui": "",
                    "arriveFirstStore": "",
                    "returnDaduTime": "",
                    "stackingDuration": "00:30",
                    "unloadingDuration": "00:30",
                    "manualOverrides": {},
                    "stores": [],
                }
                routes.append(target)

            tm = HISTORY_TIME_DATA.get(d_str, {}).get(vtype, {})
            if tm.get("d"):
                target["departTime"] = tm["d"]
            if tm.get("a"):
                target["arriveXiushui"] = tm["a"]
            if tm.get("x"):
                target["departXiushui"] = tm["x"]
            if tm.get("r"):
                target["returnDaduTime"] = tm["r"]

            new_stores = []
            times_found = []
            for s_idx, s in enumerate(it["s"]):
                arr_t = s[7] if len(s) > 7 else ""
                if arr_t:
                    times_found.append(arr_t)
                basket = str(s[8]) if len(s) > 8 and s[8] else ""
                new_stores.append({
                    "id": f"st_imp_{d_str}_{it['p']}_{s_idx}",
                    "name": s[0],
                    "arriveTime": arr_t,
                    "boxes": str(s[1]) if s[1] else "",
                    "exposedBoxes": str(s[2]) if s[2] else "",
                    "transferBoxes": str(s[3]) if s[3] else "",
                    "otherBoxes": str(s[4]) if s[4] else "",
                    "recycleTransfer": "",
                    "recycleDoc": "",
                    "recycleBasket": basket,
                    "recycleBoxes": str(s[5]) if s[5] else "",
                })
            target["stores"] = new_stores
            if times_found and not target.get("arriveFirstStore"):
                target["arriveFirstStore"] = sorted(times_found)[0]
            used_ids.add(target["id"])
            imported_count += 1

        # 套用當日對帳表運費與趟數
        fr_info = FREIGHT_IMPORT_MAP.get(d_str)
        if fr_info:
            trips, unit_price = fr_info["trips"], fr_info["unitPrice"]
            if len(routes) > trips:
                active = [r for r in routes if any(safe_int(s.get("boxes")) > 0 for s in r.get("stores", []))]
                routes = (active or routes)[:trips]
            for r_i, r in enumerate(routes):
                r["routeNo"] = str(r_i + 1)
                r.setdefault("manualOverrides", {})["freight"] = str(unit_price if r_i < trips else 0)

        save_daily_routes(d_str, wh, routes)
    return imported_count


# ==========================================
# HTML5 觸控手寫簽名板元件（手機直握防誤觸）
# ==========================================
def render_touch_signature_pad(default_filename: str):
    html_code = f"""
    <div style="border:2px dashed #94a3b8;border-radius:14px;padding:10px;background:#ffffff;text-align:center;font-family:sans-serif;">
      <div style="font-size:13px;color:#475569;margin-bottom:6px;font-weight:bold;">請在下方白框內用手指或滑鼠簽名</div>
      <canvas id="sigCanvas" width="500" height="260" style="width:100%;max-width:500px;height:220px;border:1px solid #cbd5e1;border-radius:10px;touch-action:none;background:#fff;"></canvas>
      <div style="margin-top:8px;display:flex;gap:8px;justify-content:center;">
        <button onclick="clearPad()" style="padding:8px 16px;border-radius:8px;border:1px solid #fda4af;background:#fff1f2;color:#be123c;font-weight:bold;cursor:pointer;">清除重簽</button>
        <button onclick="downloadSig()" style="padding:8px 18px;border-radius:8px;border:none;background:#0d9488;color:#ffffff;font-weight:bold;cursor:pointer;">下載簽名圖檔（再於下方選取上傳）</button>
      </div>
    </div>
    <script>
      const c = document.getElementById('sigCanvas');
      const ctx = c.getContext('2d');
      ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, c.width, c.height);
      ctx.strokeStyle = '#0f172a'; ctx.lineWidth = 3.5; ctx.lineCap = 'round';
      let drawing = false;
      function pos(e) {{
        const r = c.getBoundingClientRect();
        const t = e.touches ? e.touches[0] : e;
        return {{ x: (t.clientX - r.left) * (c.width / r.width), y: (t.clientY - r.top) * (c.height / r.height) }};
      }}
      c.addEventListener('pointerdown', e => {{ drawing = true; const p = pos(e); ctx.beginPath(); ctx.moveTo(p.x, p.y); }});
      c.addEventListener('pointermove', e => {{ if(!drawing) return; e.preventDefault(); const p = pos(e); ctx.lineTo(p.x, p.y); ctx.stroke(); }});
      window.addEventListener('pointerup', () => {{ drawing = false; }});
      function clearPad() {{ ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, c.width, c.height); }}
      function downloadSig() {{
        const a = document.createElement('a');
        a.href = c.toDataURL('image/png');
        a.download = '{default_filename}';
        a.click();
      }}
    </script>
    """
    components.html(html_code, height=315)


# ==========================================
# Streamlit 頁面設定與主介面
# ==========================================
st.set_page_config(page_title="醫藥配送彙整表 - 日翊大肚倉", page_icon="🚚", layout="wide")

if "session" not in st.session_state:
    st.session_state.session = None
if "selected_date" not in st.session_state:
    st.session_state.selected_date = get_today_str()

# --- 未登入：顯示登入入口 ---
if st.session_state.session is None:
    st.markdown("<h2 style='text-align:center;margin-top:20px;'>📦 日翊大肚倉醫藥配送入口</h2>", unsafe_allow_html=True)
    _, col_mid, _ = st.columns([1, 1.3, 1])
    with col_mid:
        with st.form("login_form"):
            identity = st.selectbox("請選擇登入身份", LOGIN_IDENTITIES)
            password = st.text_input("請輸入 3 碼登入密碼", type="password", max_chars=3, placeholder="例如 888 或 111")
            submitted = st.form_submit_button("🔐 登入系統", use_container_width=True, type="primary")
            if submitted:
                sess = authenticate(identity, password)
                if sess:
                    st.session_state.session = sess
                    st.rerun()
                else:
                    st.error("身份或密碼錯誤，請重新輸入！")
    st.stop()

# --- 已登入 ---
session = st.session_state.session
is_admin = session["role"] == "admin"
allowed_warehouses = WAREHOUSES if is_admin else [session["warehouse"]]
storage_info = init_storage()
warehouse_configs, summary_headers = load_global_state()

# 頂部狀態列
top_c1, top_c2, top_c3, top_c4 = st.columns([3, 2, 2, 1.2])
with top_c1:
    st.markdown("### 🚚 醫藥配送彙整表 <span style='font-size:14px;color:#64748b;'>大肚倉醫藥物流管理系統</span>", unsafe_allow_html=True)
with top_c2:
    sync_badge = "🟢 Firebase 雲端同步中" if storage_info["mode"] == "firebase" else "🟢 伺服器共用資料庫同步中"
    st.info(f"{sync_badge} ｜ 身份：**{session['label']}**")
with top_c3:
    picked_date = st.date_input("📅 配送日期（配送日＝進貨日）", value=datetime.strptime(st.session_state.selected_date, "%Y-%m-%d").date())
    st.session_state.selected_date = picked_date.strftime("%Y-%m-%d")
    selected_date = st.session_state.selected_date
    _, weekday_label = get_weekday_info(selected_date)
    st.caption(f"目前日期：{selected_date.replace('-', '/')} ({weekday_label})")
with top_c4:
    if st.button("🚪 登出", use_container_width=True):
        st.session_state.session = None
        st.rerun()


def filter_routes_for_session(routes: list):
    if is_admin:
        return routes
    return [
        r for r in routes
        if r.get("vehicleType") == session["vehicleType"]
        and int(r.get("vehicleIndex", 0)) == int(session["vehicleIndex"])
    ]


# 決定主分頁
tab_names = ["📋 運務士專區"]
if is_admin:
    tab_names.extend(["✏️ 配送明細（手輸專區）", "📊 配送彙整表", "🔍 查詢區", "⚙️ 車輛與排程設定"])

tabs = st.tabs(tab_names)

# ============================================================
# 分頁 1：運務士專區
# ============================================================
with tabs[0]:
    drv_wh = st.radio("選擇倉別", allowed_warehouses, horizontal=True, index=allowed_warehouses.index("正光") if "正光" in allowed_warehouses else 0, key="drv_wh")
    all_drv_routes = load_daily_routes(selected_date, drv_wh, warehouse_configs[drv_wh])
    visible_drv_routes = filter_routes_for_session(all_drv_routes)

    if not visible_drv_routes:
        st.warning("當日預設不出車或尚無您的配送路線。若為管理者可至「配送彙整表 / 配送明細」新增路線。")
    else:
        route_labels = [f"路線 {r['routeNo']}・{r['vehicleType']}" for r in visible_drv_routes]
        sel_idx = st.selectbox("選擇操作路線", range(len(visible_drv_routes)), format_func=lambda i: route_labels[i], key="drv_route_sel")
        cur_route = visible_drv_routes[sel_idx]
        cur_metrics = compute_route_metrics(cur_route, warehouse_configs[drv_wh], drv_wh)

        st.markdown(
            f"#### 🚛 {cur_route['vehicleType']}（路線 {cur_route['routeNo']}｜配送商：{cur_route.get('distributor', '-')}）"
            f" — 實際 `{cur_metrics['actualBoxes']}` / `{cur_metrics['capacity']}` 箱（`{cur_metrics['loadRateStr']}`）"
        )

        # 行車時間登錄 + 「現在」按鈕
        st.markdown("##### 1️⃣ 行車時間登錄（可輸入 4 碼如 `0830` 自動轉 `08:30`）")
        t_fields = [("departTime", "出發時間")]
        if not cur_metrics["isNormal"]:
            t_fields.extend([("arriveXiushui", "至秀水"), ("departXiushui", "秀水出發")])
        t_fields.extend([("arriveFirstStore", "至第一店時間"), ("returnDaduTime", "返回大肚倉")])

        t_cols = st.columns(len(t_fields))
        time_changed = False
        for col_ui, (f_key, f_label) in zip(t_cols, t_fields):
            with col_ui:
                new_val = st.text_input(f_label, value=cur_route.get(f_key, ""), key=f"t_{selected_date}_{drv_wh}_{cur_route['id']}_{f_key}")
                norm_val = normalize_time_input(new_val)
                if norm_val != cur_route.get(f_key, ""):
                    cur_route[f_key] = norm_val
                    time_changed = True
                if st.button(f"🕒 現在 ({f_label})", key=f"now_{selected_date}_{drv_wh}_{cur_route['id']}_{f_key}", use_container_width=True):
                    cur_route[f_key] = get_now_hhmm()
                    save_daily_routes(selected_date, drv_wh, all_drv_routes)
                    st.rerun()
        if time_changed:
            save_daily_routes(selected_date, drv_wh, all_drv_routes)
            st.rerun()

        st.divider()
        # 門市到店時間與箱數登錄
        st.markdown("##### 2️⃣ 各藥局門市到店時間、箱數與回收登錄（回收不計入出貨箱數）")
        for s_idx, st_item in enumerate(cur_metrics["computedStores"]):
            raw_store = cur_route["stores"][s_idx]
            with st.expander(f"🏥 {s_idx + 1}. {st_item['name'] or '（未填店名）'} ｜ 到店：{st_item['arriveTime'] or '--:--'} ｜ 合計：{st_item['rowTotal']} 箱 ｜ 回收：{st_item['recycleTotal']}", expanded=True):
                c1, c2, c3 = st.columns([2, 1.5, 1])
                with c1:
                    nm = st.text_input("藥局店名", value=raw_store.get("name", ""), key=f"sn_{cur_route['id']}_{s_idx}")
                with c2:
                    at = normalize_time_input(st.text_input("到店時間", value=raw_store.get("arriveTime", ""), placeholder="0830", key=f"sa_{cur_route['id']}_{s_idx}"))
                with c3:
                    st.write("")
                    st.write("")
                    if st.button("🕒 現在到店", key=f"snow_{cur_route['id']}_{s_idx}", use_container_width=True):
                        raw_store["arriveTime"] = get_now_hhmm()
                        save_daily_routes(selected_date, drv_wh, all_drv_routes)
                        st.rerun()

                b_cols = st.columns(7)
                bx = b_cols[0].number_input("箱數", min_value=0, value=safe_int(raw_store.get("boxes")), key=f"sb1_{cur_route['id']}_{s_idx}")
                ex = b_cols[1].number_input("外露箱數", min_value=0, value=safe_int(raw_store.get("exposedBoxes")), key=f"sb2_{cur_route['id']}_{s_idx}")
                tr = b_cols[2].number_input("調撥箱數", min_value=0, value=safe_int(raw_store.get("transferBoxes")), key=f"sb3_{cur_route['id']}_{s_idx}")
                ot = b_cols[3].number_input("其他", min_value=0, value=safe_int(raw_store.get("otherBoxes")), key=f"sb4_{cur_route['id']}_{s_idx}")
                rt = b_cols[4].number_input("回收-調撥", min_value=0, value=safe_int(raw_store.get("recycleTransfer")), key=f"sr1_{cur_route['id']}_{s_idx}")
                rd = b_cols[5].number_input("回收-文件", min_value=0, value=safe_int(raw_store.get("recycleDoc")), key=f"sr2_{cur_route['id']}_{s_idx}")
                rb = b_cols[6].number_input("回收-空籃", min_value=0, value=safe_int(raw_store.get("recycleBasket")), key=f"sr3_{cur_route['id']}_{s_idx}")

                updated_tuple = (nm, at, str(bx or ""), str(ex or ""), str(tr or ""), str(ot or ""), str(rt or ""), str(rd or ""), str(rb or ""))
                old_tuple = (
                    raw_store.get("name", ""), raw_store.get("arriveTime", ""),
                    str(safe_int(raw_store.get("boxes")) or ""), str(safe_int(raw_store.get("exposedBoxes")) or ""),
                    str(safe_int(raw_store.get("transferBoxes")) or ""), str(safe_int(raw_store.get("otherBoxes")) or ""),
                    str(safe_int(raw_store.get("recycleTransfer")) or ""), str(safe_int(raw_store.get("recycleDoc")) or ""),
                    str(safe_int(raw_store.get("recycleBasket")) or ""),
                )
                if updated_tuple != old_tuple:
                    raw_store["name"], raw_store["arriveTime"] = nm, at
                    raw_store["boxes"] = str(bx) if bx else ""
                    raw_store["exposedBoxes"] = str(ex) if ex else ""
                    raw_store["transferBoxes"] = str(tr) if tr else ""
                    raw_store["otherBoxes"] = str(ot) if ot else ""
                    raw_store["recycleTransfer"] = str(rt) if rt else ""
                    raw_store["recycleDoc"] = str(rd) if rd else ""
                    raw_store["recycleBasket"] = str(rb) if rb else ""
                    raw_store["recycleBoxes"] = str(rt + rd + rb) if (rt + rd + rb) > 0 else ""
                    save_daily_routes(selected_date, drv_wh, all_drv_routes)
                    st.rerun()

        if st.button("➕ 新增藥局店名列", key="drv_add_store"):
            cur_route["stores"].append({
                "id": f"st_{int(time.time()*1000)}", "name": "", "arriveTime": "",
                "boxes": "", "exposedBoxes": "", "transferBoxes": "", "otherBoxes": "",
                "recycleTransfer": "", "recycleDoc": "", "recycleBasket": "", "recycleBoxes": "",
            })
            save_daily_routes(selected_date, drv_wh, all_drv_routes)
            st.rerun()

        st.divider()
        # 拍照與線上簽名上傳
        st.markdown("##### 3️⃣ 門市拍照、門市人員簽名與日翊人員簽名")
        store_opts = ["日翊人員"] + [s.get("name") or f"門市{i+1}" for i, s in enumerate(cur_route["stores"])]
        target_sign_store = st.selectbox("選擇拍照或簽名對象", store_opts, key="media_target_store")

        m_col1, m_col2 = st.columns(2)
        with m_col1:
            st.markdown("**📷 拍照或選取照片上傳（自動壓縮同步）**")
            cam_photo = st.camera_input("開啟相機拍照", key=f"cam_{selected_date}_{cur_route['id']}_{target_sign_store}")
            if cam_photo is not None:
                if st.button("⬆️ 儲存相機照片", key="save_cam_btn", type="primary"):
                    save_media_item("photo", selected_date, drv_wh, cur_route["routeNo"], cur_route["vehicleType"], target_sign_store, cam_photo.getvalue())
                    st.success(f"已上傳「{target_sign_store}」照片！")
            up_files = st.file_uploader("或從手機相簿多選照片上傳", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True, key=f"up_{selected_date}_{cur_route['id']}")
            if up_files and st.button("⬆️ 批次上傳所選照片", key="save_batch_photo"):
                for uf in up_files:
                    save_media_item("photo", selected_date, drv_wh, cur_route["routeNo"], cur_route["vehicleType"], target_sign_store, uf.getvalue())
                st.success(f"已成功上傳 {len(up_files)} 張照片！")

        with m_col2:
            st.markdown(f"**✍️ 線上觸控手寫簽名（目前對象：{target_sign_store}）**")
            sig_fname = f"{selected_date}_{drv_wh}_{cur_route['vehicleType']}_路線{cur_route['routeNo']}_{target_sign_store}_簽名.png"
            render_touch_signature_pad(sig_fname)
            sig_up = st.file_uploader("選取剛下載的簽名檔或手寫簽名照片完成歸檔", type=["png", "jpg", "jpeg"], key=f"sigup_{selected_date}_{cur_route['id']}_{target_sign_store}")
            if sig_up and st.button("✅ 確認儲存簽名", key="save_sig_btn", type="primary"):
                save_media_item("signature", selected_date, drv_wh, cur_route["routeNo"], cur_route["vehicleType"], target_sign_store, sig_up.getvalue())
                st.success(f"已儲存「{target_sign_store}」簽名！")


# ============================================================
# 以下為管理者（日翊 888）專屬分頁
# ============================================================
if is_admin:
    # --------------------------------------------------------
    # 分頁 2：配送明細（手輸專區 + 匯入歷史資料 / PDF）
    # --------------------------------------------------------
    with tabs[1]:
        man_c1, man_c2, man_c3 = st.columns([2, 2, 2])
        with man_c1:
            man_wh = st.radio("倉別分頁", WAREHOUSES, horizontal=True, index=2, key="man_wh")
        with man_c2:
            if st.button("📥 一鍵匯入正光 10/16～12/12 歷史資料與運費", use_container_width=True):
                cnt = run_history_import(overwrite=False)
                st.success(f"匯入完成！共寫入 {cnt} 張歷史配送單並校正運費。")
        with man_c3:
            b1, b2 = st.columns(2)
            if b1.button("➕ 新增常溫車"):
                rts = load_daily_routes(selected_date, man_wh, warehouse_configs[man_wh])
                rts.append({
                    "id": f"route_norm_{int(time.time()*1000)}", "routeNo": str(len(rts) + 1),
                    "vehicleType": "常溫車", "vehicleIndex": 0, "distributor": "創新", "receiveDate": selected_date,
                    "customCapacity": "", "departTime": "", "arriveXiushui": "", "departXiushui": "",
                    "arriveFirstStore": "", "returnDaduTime": "", "stackingDuration": "00:30", "unloadingDuration": "00:30",
                    "manualOverrides": {}, "stores": get_scheduled_stores(selected_date, "常溫車", warehouse_configs[man_wh], "new"),
                })
                save_daily_routes(selected_date, man_wh, rts)
                st.rerun()
            if b2.button("➕ 新增GDP溫控車"):
                rts = load_daily_routes(selected_date, man_wh, warehouse_configs[man_wh])
                rts.append({
                    "id": f"route_gdp_{int(time.time()*1000)}", "routeNo": str(len(rts) + 1),
                    "vehicleType": "GDP溫控車", "vehicleIndex": 0, "distributor": "創新", "receiveDate": selected_date,
                    "customCapacity": "", "departTime": "", "arriveXiushui": "", "departXiushui": "",
                    "arriveFirstStore": "", "returnDaduTime": "", "stackingDuration": "00:30", "unloadingDuration": "00:30",
                    "manualOverrides": {}, "stores": get_scheduled_stores(selected_date, "GDP溫控車", warehouse_configs[man_wh], "new"),
                })
                save_daily_routes(selected_date, man_wh, rts)
                st.rerun()

        # PDF 文字層快速解析匯入
        with st.expander("📄 匯入新出貨單 PDF（自動解析文字層日期與各店箱數）"):
            pdf_file = st.file_uploader("選擇出貨調撥配送確認表 PDF", type=["pdf"])
            if pdf_file and PdfReader:
                reader = PdfReader(pdf_file)
                full_txt = "\n".join((p.extract_text() or "") for p in reader.pages)
                st.text_area("PDF 解析文字預覽", value=full_txt[:1500] or "（此 PDF 為純影像掃描檔，請直接於下方表格手輸）", height=120)

        man_routes = load_daily_routes(selected_date, man_wh, warehouse_configs[man_wh])
        if not man_routes:
            st.info("當日無預設出車路線，可點選右上方按鈕新增。")
        for r_idx, route in enumerate(man_routes):
            m = compute_route_metrics(route, warehouse_configs[man_wh], man_wh)
            with st.container(border=True):
                hc1, hc2 = st.columns([5, 1])
                hc1.markdown(
                    f"**路線 {route['routeNo']}｜{route['vehicleType']}** "
                    f"（裝載率：`{m['actualBoxes']} / {m['capacity']}` 箱 `{m['loadRateStr']}` ｜ 合計工時：`{m['totalDurationStr']}` ｜ 運費：`{m['freight']:,}` 元）"
                )
                if hc2.button("🗑️ 刪除此路線", key=f"del_r_{route['id']}"):
                    man_routes.pop(r_idx)
                    for i, rr in enumerate(man_routes):
                        rr["routeNo"] = str(i + 1)
                    save_daily_routes(selected_date, man_wh, man_routes)
                    st.rerun()

                dist_opts = list(dict.fromkeys((warehouse_configs[man_wh].get("distributors") or []) + BASE_DISTRIBUTORS))
                uc = st.columns(7)
                new_vt = uc[0].selectbox("專車型", ["常溫車", "GDP溫控車"], index=0 if route["vehicleType"] == "常溫車" else 1, key=f"m_vt_{route['id']}")
                new_ds = uc[1].selectbox("配送商", dist_opts, index=dist_opts.index(route["distributor"]) if route.get("distributor") in dist_opts else 0, key=f"m_ds_{route['id']}")
                new_dp = normalize_time_input(uc[2].text_input("出發時間", value=route.get("departTime", ""), key=f"m_dp_{route['id']}"))
                new_ax = normalize_time_input(uc[3].text_input("至秀水", value=route.get("arriveXiushui", ""), disabled=m["isNormal"], key=f"m_ax_{route['id']}"))
                new_dx = normalize_time_input(uc[4].text_input("秀水出發", value=route.get("departXiushui", ""), disabled=m["isNormal"], key=f"m_dx_{route['id']}"))
                new_af = normalize_time_input(uc[5].text_input("至第一店", value=route.get("arriveFirstStore", ""), key=f"m_af_{route['id']}"))
                new_rd = normalize_time_input(uc[6].text_input("返回大肚倉", value=route.get("returnDaduTime", ""), key=f"m_rd_{route['id']}"))

                df_stores = pd.DataFrame([
                    {
                        "藥局店名": s.get("name", ""),
                        "到店時間": s.get("arriveTime", ""),
                        "箱數": safe_int(s.get("boxes")),
                        "外露箱數": safe_int(s.get("exposedBoxes")),
                        "調撥箱數": safe_int(s.get("transferBoxes")),
                        "其他": safe_int(s.get("otherBoxes")),
                        "回收-調撥": safe_int(s.get("recycleTransfer")),
                        "回收-文件": safe_int(s.get("recycleDoc")),
                        "回收-空籃": safe_int(s.get("recycleBasket")),
                    }
                    for s in route.get("stores", [])
                ])

                edited_df = st.data_editor(
                    df_stores,
                    num_rows="dynamic",
                    use_container_width=True,
                    key=f"editor_{selected_date}_{man_wh}_{route['id']}",
                )

                if st.button(f"💾 儲存路線 {route['routeNo']} 明細", key=f"save_man_{route['id']}", type="primary"):
                    route["vehicleType"] = new_vt
                    route["distributor"] = new_ds
                    route["departTime"] = new_dp
                    route["arriveXiushui"] = new_ax
                    route["departXiushui"] = new_dx
                    route["arriveFirstStore"] = new_af
                    route["returnDaduTime"] = new_rd
                    next_stores = []
                    for idx_r, row_s in edited_df.iterrows():
                        rt_v = safe_int(row_s.get("回收-調撥"))
                        rd_v = safe_int(row_s.get("回收-文件"))
                        rb_v = safe_int(row_s.get("回收-空籃"))
                        next_stores.append({
                            "id": f"st_{route['id']}_{idx_r}",
                            "name": str(row_s.get("藥局店名") or "").strip(),
                            "arriveTime": normalize_time_input(row_s.get("到店時間") or ""),
                            "boxes": str(safe_int(row_s.get("箱數")) or ""),
                            "exposedBoxes": str(safe_int(row_s.get("外露箱數")) or ""),
                            "transferBoxes": str(safe_int(row_s.get("調撥箱數")) or ""),
                            "otherBoxes": str(safe_int(row_s.get("其他")) or ""),
                            "recycleTransfer": str(rt_v or ""),
                            "recycleDoc": str(rd_v or ""),
                            "recycleBasket": str(rb_v or ""),
                            "recycleBoxes": str((rt_v + rd_v + rb_v) or ""),
                        })
                    route["stores"] = next_stores
                    save_daily_routes(selected_date, man_wh, man_routes)
                    st.success(f"路線 {route['routeNo']} 已儲存同步！")
                    st.rerun()

    # --------------------------------------------------------
    # 分頁 3：配送彙整表（18 欄 + 一鍵生成回報文字與 PNG 圖檔）
    # --------------------------------------------------------
    with tabs[2]:
        sum_wh = st.radio("倉別分頁", WAREHOUSES, horizontal=True, index=2, key="sum_wh")
        sum_routes = load_daily_routes(selected_date, sum_wh, warehouse_configs[sum_wh])
        computed_list = [(r, compute_route_metrics(r, warehouse_configs[sum_wh], sum_wh)) for r in sum_routes]

        if not computed_list:
            st.info("當日尚無配送路線。")
        else:
            rows_summary = []
            for r, m in computed_list:
                rows_summary.append({
                    summary_headers["routeNo"]: r["routeNo"],
                    summary_headers["vehicleType"]: r["vehicleType"],
                    summary_headers["distributor"]: r.get("distributor", ""),
                    summary_headers["capacity"]: m["capacity"],
                    summary_headers["actualBoxes"]: m["actualBoxes"],
                    summary_headers["loadRate"]: m["loadRateStr"],
                    summary_headers["firstStoreTime"]: m["firstStoreTime"] or "--:--",
                    summary_headers["lastStoreTime"]: m["lastStoreTime"] or "--:--",
                    summary_headers["workDuration"]: m["workDurationStr"],
                    summary_headers["stackingDuration"]: m["stackingStr"],
                    summary_headers["toFirstStoreDuration"]: m["toFirstStoreStr"] if m["isNormal"] else "-",
                    summary_headers["toXiushuiDuration"]: "-" if m["isNormal"] else m["toXiushuiStr"],
                    summary_headers["xiushuiToFirstDuration"]: "-" if m["isNormal"] else m["xiushuiToFirstStr"],
                    summary_headers["returnDaduDuration"]: m["returnDaduStr"],
                    summary_headers["unloadingDuration"]: m["unloadingStr"],
                    summary_headers["totalDuration"]: m["totalDurationStr"],
                    summary_headers["mileage"]: round(m["mileage"], 1),
                    summary_headers["freight"]: m["freight"],
                })
            st.dataframe(pd.DataFrame(rows_summary), use_container_width=True, hide_index=True)

            tot_cap = sum(m["capacity"] for _, m in computed_list)
            tot_act = sum(m["actualBoxes"] for _, m in computed_list)
            tot_rate = f"{(tot_act / tot_cap * 100):.1f}%" if tot_cap > 0 else "0.0%"
            tot_work = format_minutes_to_hhmm(sum(m["workDurationMin"] for _, m in computed_list))
            tot_dur = format_minutes_to_hhmm(sum(m["totalDurationMin"] for _, m in computed_list))
            tot_km = round(sum(m["mileage"] for _, m in computed_list), 1)
            tot_fr = sum(m["freight"] for _, m in computed_list)

            mc = st.columns(6)
            mc[0].metric("總車型箱數", f"{tot_cap} 箱")
            mc[1].metric("總實際箱數", f"{tot_act} 箱")
            mc[2].metric("平均裝載率", tot_rate)
            mc[3].metric("合計總工時", tot_dur, f"作業工時 {tot_work}")
            mc[4].metric("總出返廠里程", f"{tot_km} km")
            mc[5].metric("當日總運費", f"{tot_fr:,} 元")

            # 手動微調里程/運費/爆量
            with st.expander("🔧 手動微調單一路線（實際箱數／里程／運費／爆量加成）"):
                for r, m in computed_list:
                    ov = r.setdefault("manualOverrides", {})
                    oc = st.columns(5)
                    oc[0].markdown(f"**路線 {r['routeNo']} ({r['vehicleType']})**")
                    n_ab = oc[1].text_input("覆寫實際箱數(空白=自動)", value=str(ov.get("actualBoxes", "")), key=f"ov_ab_{r['id']}")
                    n_km = oc[2].text_input(f"覆寫里程(自動 {m['autoMileage']} km)", value=str(ov.get("mileage", "")), key=f"ov_km_{r['id']}")
                    n_fr = oc[3].text_input(f"覆寫運費(自動 {m['autoFreight']} 元)", value=str(ov.get("freight", "")), key=f"ov_fr_{r['id']}")
                    n_ol = oc[4].checkbox("手動爆量加計", value=bool(ov.get("manualOverload", False)), key=f"ov_ol_{r['id']}")
                    if (n_ab, n_km, n_fr, n_ol) != (str(ov.get("actualBoxes", "")), str(ov.get("mileage", "")), str(ov.get("freight", "")), bool(ov.get("manualOverload", False))):
                        ov["actualBoxes"], ov["mileage"], ov["freight"], ov["manualOverload"] = n_ab.strip(), n_km.strip(), n_fr.strip(), n_ol
                        save_daily_routes(selected_date, sum_wh, sum_routes)
                        st.rerun()

            # 一鍵生成回報文字與圖片
            st.divider()
            st.markdown("##### 📲 一鍵生成大肚運務課醫藥配送回報（LINE 文字 ＋ 三欄式回報圖片）")
            rep_txt = build_daily_report_text(selected_date, computed_list)
            rc1, rc2 = st.columns([1.2, 1.5])
            with rc1:
                edited_rep = st.text_area("回報文字（可直接複製貼上 LINE，或修改後產生圖片）", value=rep_txt, height=320)
            with rc2:
                png_bytes = render_report_image_bytes(edited_rep)
                st.image(png_bytes, caption="回報圖片預覽", use_container_width=True)
                st.download_button(
                    "⬇️ 下載回報圖片 (.png)",
                    data=png_bytes,
                    file_name=f"{selected_date}_大肚運務課醫藥配送回報.png",
                    mime="image/png",
                    type="primary",
                    use_container_width=True,
                )

        with st.expander("✏️ 手動修改「配送彙整表」18 個欄位標題"):
            h_cols = st.columns(3)
            new_headers = dict(summary_headers)
            for idx, hk in enumerate(SUMMARY_HEADER_KEYS):
                new_headers[hk] = h_cols[idx % 3].text_input(f"欄位 {idx+1} ({DEFAULT_SUMMARY_HEADERS[hk]})", value=summary_headers.get(hk, DEFAULT_SUMMARY_HEADERS[hk]), key=f"hdr_{hk}")
            if st.button("💾 儲存自訂表格標題"):
                save_global_state(warehouse_configs, new_headers)
                st.success("標題已更新！")
                st.rerun()

    # --------------------------------------------------------
    # 分頁 4：查詢區（日/月彙整 + Excel .xlsx 下載 + 照片簽名查詢）
    # --------------------------------------------------------
    with tabs[3]:
        qc = st.columns(6)
        q_start = qc[0].date_input("起始日期", value=date.today() - timedelta(days=30), key="q_s").strftime("%Y-%m-%d")
        q_end = qc[1].date_input("結束日期", value=date.today(), key="q_e").strftime("%Y-%m-%d")
        q_gran = qc[2].selectbox("日別", ["日", "月"])
        q_vt = qc[3].selectbox("車型項目", ["全選", "常溫車", "GDP溫控車"])
        q_wh = qc[4].selectbox("倉別", ["全選"] + WAREHOUSES)
        all_dists = list(dict.fromkeys(BASE_DISTRIBUTORS + [d for w in WAREHOUSES for d in warehouse_configs[w].get("distributors", [])]))
        q_dist = qc[5].selectbox("配送商", ["全選"] + all_dists)

        candidate_dates = set(list_saved_dates()) | {selected_date}
        target_dates = sorted(d for d in candidate_dates if q_start <= d <= q_end)
        target_whs = WAREHOUSES if q_wh == "全選" else [q_wh]

        flat_rows = []
        for d_str in target_dates:
            for wh in target_whs:
                rts = load_daily_routes(d_str, wh, warehouse_configs[wh])
                for r in rts:
                    if q_vt != "全選" and r.get("vehicleType") != q_vt:
                        continue
                    if q_dist != "全選" and r.get("distributor") != q_dist:
                        continue
                    m = compute_route_metrics(r, warehouse_configs[wh], wh)
                    flat_rows.append({
                        "配送日": d_str.replace("-", "/"),
                        "月份": d_str[:7].replace("-", "/"),
                        "進貨日": (r.get("receiveDate") or d_str).replace("-", "/"),
                        "倉別": wh,
                        "路線": r["routeNo"],
                        "車型": r["vehicleType"],
                        "車牌": m["vehicleMeta"].get("plate") or "-",
                        "運務士": m["vehicleMeta"].get("driver") or "-",
                        "配送商": r.get("distributor") or "-",
                        "車型箱數": m["capacity"],
                        "實際箱數": m["actualBoxes"],
                        "裝載率": m["loadRateStr"],
                        "首店時間": m["firstStoreTime"] or "--:--",
                        "末店時間": m["lastStoreTime"] or "--:--",
                        "作業工時(分)": m["workDurationMin"],
                        "作業工時": m["workDurationStr"],
                        "合計工時(分)": m["totalDurationMin"],
                        "合計工時": m["totalDurationStr"],
                        "里程(km)": round(m["mileage"], 1),
                        "運費(元)": m["freight"],
                    })

        if q_gran == "月" and flat_rows:
            df_raw = pd.DataFrame(flat_rows)
            grouped = []
            for (mk, wh, vt, ds), grp in df_raw.groupby(["月份", "倉別", "車型", "配送商"]):
                cap_s = int(grp["車型箱數"].sum())
                act_s = int(grp["實際箱數"].sum())
                grouped.append({
                    "配送日": f"{mk} (月計)",
                    "倉別": wh,
                    "路線": f"共 {len(grp)} 趟",
                    "車型": vt,
                    "配送商": ds,
                    "車型箱數": cap_s,
                    "實際箱數": act_s,
                    "裝載率": f"{(act_s / cap_s * 100):.1f}%" if cap_s > 0 else "0.0%",
                    "作業工時": format_minutes_to_hhmm(int(grp["作業工時(分)"].sum())),
                    "合計工時": format_minutes_to_hhmm(int(grp["合計工時(分)"].sum())),
                    "里程(km)": round(float(grp["里程(km)"].sum()), 1),
                    "運費(元)": int(grp["運費(元)"].sum()),
                })
            df_show = pd.DataFrame(grouped)
        else:
            df_show = pd.DataFrame(flat_rows).drop(columns=["月份", "作業工時(分)", "合計工時(分)"], errors="ignore")

        st.markdown(f"#### 查詢結果（共 `{len(df_show)}` 筆）")
        if not df_show.empty:
            st.dataframe(df_show, use_container_width=True, hide_index=True)
            xlsx_data = build_xlsx_bytes(f"醫藥配送查詢報表（{q_start} ~ {q_end}）", df_show)
            st.download_button(
                "📥 下載 EXCEL 報表 (.xlsx)",
                data=xlsx_data,
                file_name=f"醫藥配送彙整報表_{q_start}_{q_end}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary",
            )
        else:
            st.info("查無符合條件的配送資料。")

        st.divider()
        st.markdown("#### 🖼️ 照片與簽名查詢")
        media_list = query_media_items(q_start, q_end, q_wh, q_vt)
        if not media_list:
            st.caption("此區間尚無上傳的照片或簽名。")
        else:
            m_grid = st.columns(4)
            for idx_m, item in enumerate(media_list):
                with m_grid[idx_m % 4]:
                    img_bytes = base64.b64decode(item["dataB64"])
                    tag = "✍️ 簽名" if item["kind"] == "signature" else "📷 照片"
                    st.image(img_bytes, caption=f"{tag}｜{item['dateStr']} {item['warehouse']} {item['storeName']}", use_container_width=True)
                    ext = "png" if item["kind"] == "signature" else "jpg"
                    st.download_button("下載", data=img_bytes, file_name=f"{item['dateStr']}_{item['warehouse']}_{item['storeName']}.{ext}", key=f"dl_{item['id']}")
                    if st.button("刪除", key=f"delm_{item['id']}"):
                        delete_media_item(item["id"])
                        st.rerun()

    # --------------------------------------------------------
    # 分頁 5：車輛與排程設定
    # --------------------------------------------------------
    with tabs[4]:
        cfg_wh = st.radio("選擇設定倉別", WAREHOUSES, horizontal=True, index=2, key="cfg_wh")
        cur_cfg = copy.deepcopy(warehouse_configs[cfg_wh])

        st.markdown(f"#### 🚛 {cfg_wh}倉 — 常溫車與 GDP 溫控車設定")
        for v_key, v_title in [("normalVehicles", "常溫車清單"), ("gdpVehicles", "GDP溫控車清單")]:
            st.markdown(f"**{v_title}**")
            v_df = pd.DataFrame(cur_cfg.get(v_key, []))
            if v_df.empty:
                v_df = pd.DataFrame([{"plate": "", "driver": "", "tonnage": "", "capacity": "", "freight": "", "startDate": ""}])
            cols_order = [c for c in ["plate", "driver", "tonnage", "capacity", "freight", "startDate"] if c in v_df.columns]
            edited_v = st.data_editor(
                v_df[cols_order],
                column_config={
                    "plate": "車牌", "driver": "運務士", "tonnage": "車型噸數",
                    "capacity": "總裝載數(箱)", "freight": "單趟運費(元)", "startDate": "開始日期(YYYY-MM-DD，空白=一直有效)"
                },
                num_rows="dynamic",
                use_container_width=True,
                key=f"cfg_{cfg_wh}_{v_key}",
            )
            cur_cfg[v_key] = [
                {"id": f"{cfg_wh}_{v_key}_{i}", **{k: str(row.get(k, "") or "") for k in ["plate", "driver", "tonnage", "capacity", "freight", "startDate"]}}
                for i, row in edited_v.iterrows()
            ]

        st.markdown("#### 📅 排程店名與預設工時設定")
        for r_i, rule in enumerate(cur_cfg.get("scheduleRules", [])):
            rc1, rc2, rc3 = st.columns([2, 1.2, 4])
            rule["label"] = rc1.text_input("排程名稱", value=rule.get("label", ""), key=f"rl_{cfg_wh}_{r_i}")
            rule["vehicleType"] = rc2.selectbox("車型", ["常溫車", "GDP溫控車"], index=0 if rule.get("vehicleType") == "常溫車" else 1, key=f"rv_{cfg_wh}_{r_i}")
            rule["storesText"] = rc3.text_input("藥局店名（以頓號「、」分隔）", value=rule.get("storesText", ""), key=f"rs_{cfg_wh}_{r_i}")

        dc1, dc2, dc3 = st.columns(3)
        dist_str = dc1.text_input("配送商清單（以頓號「、」分隔）", value="、".join(cur_cfg.get("distributors", [])), key=f"cd_{cfg_wh}")
        cur_cfg["distributors"] = parse_store_list_text(dist_str)
        cur_cfg["defaultStacking"] = normalize_time_input(dc2.text_input("預設疊貨工時", value=cur_cfg.get("defaultStacking", "00:30"), key=f"cs_{cfg_wh}"))
        cur_cfg["defaultUnloading"] = normalize_time_input(dc3.text_input("預設下貨工時", value=cur_cfg.get("defaultUnloading", "00:30"), key=f"cu_{cfg_wh}"))
        cur_cfg["storeCoords"] = st.text_area("門市精準座標（選填，每行一間：`店名=緯度,經度`）", value=cur_cfg.get("storeCoords", ""), height=90, key=f"cc_{cfg_wh}")

        if st.button(f"💾 儲存「{cfg_wh}」倉設定並同步", type="primary"):
            warehouse_configs[cfg_wh] = cur_cfg
            save_global_state(warehouse_configs, summary_headers)
            st.success(f"已儲存「{cfg_wh}」倉設定！")
            st.rerun()
