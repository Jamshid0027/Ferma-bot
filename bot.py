"""
Ferma Boshqaruv Telegram Bot
aiogram 3.x + Firebase

Funksiyalar:
- Ferma egasi email/parol bilan kirish
- Hisobot ko'rish (daromad/harajat/foyda)
- Ombor qoldiqlari
- Sotuv qo'shish
- Harajat qo'shish
- Real-time xabarnomalar (ombor/sotuv/harajat o'zgarganda)
- Kunlik kechqurungi jamlanma hisobot
"""
import os
import asyncio
import logging
from datetime import datetime
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove,
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

import firebase_db as fdb
from firebase_admin import auth as fb_auth

load_dotenv()
logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN")

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# Foydalanuvchi sessiyalari (telegram_id -> {farm_id, farm_nomi})
sessions = {}

TASHKENT_TZ = ZoneInfo("Asia/Tashkent")
KUNLIK_SOAT = 21  # kunlik jamlanma har kuni shu soatda yuboriladi

# Asosiy asyncio event loop (boshqa thread'lardan xabar yuborish uchun)
MAIN_LOOP = None
# Faol Firestore tinglovchilar: chat_id -> [watch1, watch2, watch3]
faol_tinglovchilar = {}


# ============================================================
# REAL-TIME XABARNOMALAR
# ============================================================

def _real_vaqt_xabar(chat_id, matn):
    """Firestore listener boshqa thread'da ishlaydi — asosiy loop orqali xabar yuboramiz."""
    if MAIN_LOOP is None:
        return
    asyncio.run_coroutine_threadsafe(_xabar_yubor_async(chat_id, matn), MAIN_LOOP)


async def _xabar_yubor_async(chat_id, matn):
    try:
        await bot.send_message(chat_id, matn, parse_mode="HTML")
    except Exception as e:
        logging.error(f"Xabar yuborishda xato ({chat_id}): {e}")


def _ombor_harakat_ozgardi(changes, chat_id, farm_id):
    for change in changes:
        if change.type.name != "ADDED":
            continue
        d = change.document.to_dict()
        miqdor = d.get("miqdor", 0) or 0
        narxi = fdb.mahsulot_narxi_topish(farm_id, d.get("nomi"), d.get("turi"))
        qiymat = miqdor * narxi
        if d.get("yonalish") == "kirim":
            qayer = f"\n📍 {d.get('qayerdan')}" if d.get("qayerdan") else ""
            matn = (f"📥 <b>Omborga kirim tushdi</b>\n"
                    f"{d.get('nomi')}: {miqdor:g} {d.get('birlik','dona')}{qayer}\n"
                    f"💰 {qiymat:,.0f} so'mlik")
        else:
            qayer = f"\n📍 {d.get('qayerga')}" if d.get("qayerga") else ""
            matn = (f"📤 <b>Ombordan chiqim bo'ldi</b>\n"
                    f"{d.get('nomi')}: {miqdor:g} {d.get('birlik','dona')}{qayer}\n"
                    f"💰 {qiymat:,.0f} so'mlik")
        _real_vaqt_xabar(chat_id, matn)


def _sotuv_ozgardi(changes, chat_id, farm_id):
    for change in changes:
        if change.type.name != "ADDED":
            continue
        d = change.document.to_dict()
        soni = d.get("soni", 0) or 0
        narxi = d.get("narxi", 0) or 0
        jami = d.get("jami", soni * narxi) or 0
        xaridor = f"\n👤 {d.get('xaridorIsmi')}" if d.get("xaridorIsmi") else ""
        matn = (f"💰 <b>Yangi sotuv!</b>\n"
                f"{d.get('nomi')}: {soni:g} ta × {narxi:,.0f} so'mdan\n"
                f"Jami: <b>{jami:,.0f} so'm</b>{xaridor}")
        _real_vaqt_xabar(chat_id, matn)


def _harajat_ozgardi(changes, chat_id, farm_id):
    for change in changes:
        if change.type.name != "ADDED":
            continue
        d = change.document.to_dict()
        izoh = f"\n📝 {d.get('izoh')}" if d.get("izoh") else ""
        matn = (f"💸 <b>Yangi harajat</b>\n"
                f"{d.get('turi')}: <b>{d.get('summa', 0):,.0f} so'm</b>{izoh}")
        _real_vaqt_xabar(chat_id, matn)


def tinglashni_boshlash(chat_id, farm_id):
    """Ferma uchun real-time Firestore tinglovchilarni ishga tushiradi."""
    if chat_id in faol_tinglovchilar:
        return  # allaqachon tinglanmoqda
    db = fdb.get_db()
    # Har bir tinglovchi birinchi chaqirilganda BARCHA mavjud hujjatlarni "ADDED" deb beradi —
    # buni e'tiborsiz qoldirish uchun flag ishlatamiz (faqat haqiqiy YANGI hujjatlarga reaksiya)
    holat = {"ombor": True, "sotuv": True, "harajat": True}

    def ombor_cb(col_snap, changes, read_time):
        if holat["ombor"]:
            holat["ombor"] = False
            return
        _ombor_harakat_ozgardi(changes, chat_id, farm_id)

    def sotuv_cb(col_snap, changes, read_time):
        if holat["sotuv"]:
            holat["sotuv"] = False
            return
        _sotuv_ozgardi(changes, chat_id, farm_id)

    def harajat_cb(col_snap, changes, read_time):
        if holat["harajat"]:
            holat["harajat"] = False
            return
        _harajat_ozgardi(changes, chat_id, farm_id)

    w1 = db.collection("farms").document(farm_id).collection("omborHarakat").on_snapshot(ombor_cb)
    w2 = db.collection("farms").document(farm_id).collection("sotuv").on_snapshot(sotuv_cb)
    w3 = db.collection("farms").document(farm_id).collection("harajatlar").on_snapshot(harajat_cb)
    faol_tinglovchilar[chat_id] = [w1, w2, w3]
    logging.info(f"Xabarnoma tinglovchilari ishga tushdi: chat={chat_id}, farm={farm_id}")


def tinglashni_toxtat(chat_id):
    """Chiqishda tinglovchilarni to'xtatadi."""
    watchers = faol_tinglovchilar.pop(chat_id, [])
    for w in watchers:
        try:
            w.unsubscribe()
        except Exception:
            pass


# ============================================================
# KUNLIK KECHQURUNGI JAMLANMA HISOBOT
# ============================================================

async def kunlik_hisobot_yubor(chat_id, farm_id, farm_nomi):
    bugun = fdb._bugun()
    malumot = fdb.kunlik_harakatlar(farm_id, bugun)
    kirim = [h for h in malumot["omborHarakat"] if h.get("yonalish") == "kirim"]
    chiqim = [h for h in malumot["omborHarakat"] if h.get("yonalish") == "chiqim"]
    sotuvlar = malumot["sotuv"]
    harajatlar = malumot["harajatlar"]

    if not (kirim or chiqim or sotuvlar or harajatlar):
        return  # bugun hech qanday harakat bo'lmagan — yubormaymiz

    narx_keshi = {}
    def narx_ol(nomi, turi):
        key = (nomi, turi)
        if key not in narx_keshi:
            narx_keshi[key] = fdb.mahsulot_narxi_topish(farm_id, nomi, turi)
        return narx_keshi[key]

    hozir = datetime.now(TASHKENT_TZ)
    matn = f"🌙 <b>Kunlik hisobot</b> — {farm_nomi}\n📅 {hozir.strftime('%d.%m.%Y')}\n\n"

    if kirim:
        matn += "📥 <b>Omborga kirim:</b>\n"
        jami = 0
        for k in kirim:
            qiymat = (k.get("miqdor", 0) or 0) * narx_ol(k.get("nomi"), k.get("turi"))
            jami += qiymat
            matn += f"  • {k.get('nomi')}: {k.get('miqdor', 0):g} {k.get('birlik','dona')} — {qiymat:,.0f} so'm\n"
        matn += f"  <b>Jami kirim: {jami:,.0f} so'm</b>\n\n"

    if chiqim:
        matn += "📤 <b>Ombordan chiqim:</b>\n"
        jami = 0
        for c in chiqim:
            qiymat = (c.get("miqdor", 0) or 0) * narx_ol(c.get("nomi"), c.get("turi"))
            jami += qiymat
            qayer = f" ({c.get('qayerga')})" if c.get("qayerga") else ""
            matn += f"  • {c.get('nomi')}: {c.get('miqdor', 0):g} {c.get('birlik','dona')}{qayer} — {qiymat:,.0f} so'm\n"
        matn += f"  <b>Jami chiqim: {jami:,.0f} so'm</b>\n\n"

    if sotuvlar:
        matn += "💰 <b>Sotuvlar:</b>\n"
        jami = 0
        for sv in sotuvlar:
            jami += sv.get("jami", 0) or 0
            matn += f"  • {sv.get('nomi')}: {sv.get('soni', 0):g} ta × {sv.get('narxi', 0):,.0f} = {sv.get('jami', 0):,.0f} so'm\n"
        matn += f"  <b>Jami sotuv: {jami:,.0f} so'm</b>\n\n"

    if harajatlar:
        matn += "💸 <b>Harajatlar:</b>\n"
        jami = 0
        for h in harajatlar:
            jami += h.get("summa", 0) or 0
            izoh = f" ({h.get('izoh')})" if h.get("izoh") else ""
            matn += f"  • {h.get('turi')}: {h.get('summa', 0):,.0f} so'm{izoh}\n"
        matn += f"  <b>Jami harajat: {jami:,.0f} so'm</b>\n\n"

    daromad = sum(sv.get("jami", 0) or 0 for sv in sotuvlar)
    harajat = sum(h.get("summa", 0) or 0 for h in harajatlar)
    matn += f"📊 Bugungi foyda: <b>{daromad - harajat:,.0f} so'm</b>"

    try:
        await bot.send_message(chat_id, matn, parse_mode="HTML")
    except Exception as e:
        logging.error(f"Kunlik hisobot yuborishda xato ({chat_id}): {e}")


async def kunlik_hisobot_loop():
    """Har kuni belgilangan soatda (KUNLIK_SOAT) barcha ulangan fermalarga jamlanma yuboradi."""
    yuborilgan = {}  # chat_id -> oxirgi yuborilgan sana (str)
    while True:
        try:
            hozir = datetime.now(TASHKENT_TZ)
            if hozir.hour == KUNLIK_SOAT:
                bugun = hozir.date().isoformat()
                for u in fdb.bot_ulanishlar_ol():
                    chat_id = u.get("chatId")
                    if yuborilgan.get(chat_id) != bugun:
                        await kunlik_hisobot_yubor(chat_id, u.get("farmId"), u.get("farmNomi", "Ferma"))
                        yuborilgan[chat_id] = bugun
        except Exception as e:
            logging.error(f"Kunlik hisobot sikli xatosi: {e}")
        await asyncio.sleep(60)  # har daqiqada tekshiradi


# ============================================================
# HOLATLAR (FSM)
# ============================================================
class Login(StatesGroup):
    email = State()
    parol = State()


class SotuvQosh(StatesGroup):
    mahsulot = State()
    soni = State()
    narxi = State()
    xaridor = State()


class HarajatQosh(StatesGroup):
    turi = State()
    summa = State()
    izoh = State()


# ============================================================
# KLAVIATURALAR
# ============================================================
def asosiy_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📊 Hisobot"), KeyboardButton(text="📦 Ombor")],
            [KeyboardButton(text="💰 Sotuv qo'shish"), KeyboardButton(text="💸 Harajat qo'shish")],
            [KeyboardButton(text="🚪 Chiqish")],
        ],
        resize_keyboard=True,
    )


def bekor_btn():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Bekor qilish")]],
        resize_keyboard=True,
    )


# ============================================================
# /start va LOGIN
# ============================================================
@dp.message(Command("start"))
async def start_cmd(message: Message, state: FSMContext):
    await state.clear()
    tid = message.from_user.id
    if tid in sessions:
        await message.answer(
            f"🐔 Xush kelibsiz!\nFerma: <b>{sessions[tid]['farm_nomi']}</b>",
            reply_markup=asosiy_menu(), parse_mode="HTML",
        )
    else:
        await message.answer(
            "🐔 <b>Ferma Boshqaruv Tizimi</b>\n\n"
            "Davom etish uchun ferma egasining email manzilini kiriting:",
            parse_mode="HTML", reply_markup=ReplyKeyboardRemove(),
        )
        await state.set_state(Login.email)


@dp.message(Login.email)
async def login_email(message: Message, state: FSMContext):
    await state.update_data(email=message.text.strip())
    await message.answer("🔒 Endi parolni kiriting:")
    await state.set_state(Login.parol)


@dp.message(Login.parol)
async def login_parol(message: Message, state: FSMContext):
    data = await state.get_data()
    email = data["email"]
    parol = message.text.strip()

    # Parolni o'chirish (xavfsizlik)
    try:
        await message.delete()
    except Exception:
        pass

    # Firebase Auth orqali tekshirish
    # Eslatma: Admin SDK parolni to'g'ridan-to'g'ri tekshira olmaydi,
    # shuning uchun REST API orqali tekshiramiz
    import urllib.request
    import urllib.error
    import json as _json

    api_key = os.getenv("FIREBASE_API_KEY")
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={api_key}"
    payload = _json.dumps({"email": email, "password": parol, "returnSecureToken": True}).encode()

    try:
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        resp = urllib.request.urlopen(req)
        result = _json.loads(resp.read())
        uid = result["localId"]
    except urllib.error.HTTPError:
        await message.answer(
            "❌ Email yoki parol noto'g'ri. Qaytadan urinish uchun /start bosing.",
            reply_markup=ReplyKeyboardRemove(),
        )
        await state.clear()
        return

    # Fermalarni olish
    fermalar = fdb.fermalar_ol(uid)
    if not fermalar:
        await message.answer("⚠️ Sizda ferma topilmadi. Avval saytda ferma yarating.")
        await state.clear()
        return

    # Birinchi fermani tanlash (keyin tanlash qo'shsa bo'ladi)
    ferma = fermalar[0]
    sessions[message.from_user.id] = {
        "farm_id": ferma["id"],
        "farm_nomi": ferma.get("nomi", "Ferma"),
        "uid": uid,
    }
    # Xabarnomalar uchun ulanishni saqlash va real-time tinglashni boshlash
    fdb.bot_ulanish_saqla(message.from_user.id, ferma["id"], ferma.get("nomi", "Ferma"), uid)
    tinglashni_boshlash(message.from_user.id, ferma["id"])

    await state.clear()
    await message.answer(
        f"✅ Muvaffaqiyatli kirdingiz!\n🐔 Ferma: <b>{ferma.get('nomi')}</b>\n\n"
        f"🔔 Endi ombor/sotuv/harajat o'zgarishlari haqida xabarnoma olasiz.",
        reply_markup=asosiy_menu(), parse_mode="HTML",
    )


# ============================================================
# CHIQISH
# ============================================================
@dp.message(F.text == "🚪 Chiqish")
async def chiqish(message: Message, state: FSMContext):
    sessions.pop(message.from_user.id, None)
    fdb.bot_ulanish_ochir(message.from_user.id)
    tinglashni_toxtat(message.from_user.id)
    await state.clear()
    await message.answer("🚪 Chiqdingiz. Qayta kirish uchun /start bosing.", reply_markup=ReplyKeyboardRemove())


# ============================================================
# HIMOYA - sessiya tekshirish
# ============================================================
def tekshir(message):
    return sessions.get(message.from_user.id)


# ============================================================
# 📊 HISOBOT
# ============================================================
@dp.message(F.text == "📊 Hisobot")
async def hisobot(message: Message):
    s = tekshir(message)
    if not s:
        await message.answer("Avval /start bosib kiring.")
        return

    h = fdb.hisobot_ol(s["farm_id"])
    matn = f"📊 <b>HISOBOT — {s['farm_nomi']}</b>\n\n"
    matn += f"💰 Jami daromad: <b>{h['daromad']:,} so'm</b>\n"
    matn += f"💸 Jami harajat: <b>{h['harajat']:,} so'm</b>\n"
    foyda_belgi = "🟢" if h["foyda"] >= 0 else "🔴"
    matn += f"{foyda_belgi} Sof foyda: <b>{h['foyda']:,} so'm</b>\n\n"

    if h["daromad_turi"]:
        matn += "<b>Daromad tarkibi:</b>\n"
        for t, v in h["daromad_turi"].items():
            matn += f"  • {t}: {v:,} so'm\n"
        matn += "\n"

    if h["harajat_turi"]:
        matn += "<b>Harajat tarkibi:</b>\n"
        for t, v in h["harajat_turi"].items():
            matn += f"  • {t}: {v:,} so'm\n"

    if h["daromad"] == 0 and h["harajat"] == 0:
        matn += "\n<i>Hali ma'lumot yo'q.</i>"

    await message.answer(matn, parse_mode="HTML")


# ============================================================
# 📦 OMBOR
# ============================================================
@dp.message(F.text == "📦 Ombor")
async def ombor(message: Message):
    s = tekshir(message)
    if not s:
        await message.answer("Avval /start bosib kiring.")
        return

    mahsulotlar = fdb.ombor_ol(s["farm_id"])
    if not mahsulotlar:
        await message.answer("📦 Ombor bo'sh.")
        return

    ikon = {"Yem": "🌾", "Dori": "💊", "Tuxum": "🥚", "ZotTuxum": "🧬", "Gosht": "🥩"}
    matn = f"📦 <b>OMBOR — {s['farm_nomi']}</b>\n\n"
    jami_qiymat = 0
    for m in mahsulotlar:
        i = ikon.get(m.get("turi"), "📦")
        miqdor = m.get("miqdor", 0) or 0
        narxi = m.get("narxi", 0) or 0
        birlik = m.get("birlik", "dona")
        qiymat = miqdor * narxi
        jami_qiymat += qiymat
        matn += f"{i} <b>{m.get('nomi')}</b>\n"
        matn += f"    {miqdor:g} {birlik} × {narxi:,.0f} so'm = <b>{qiymat:,.0f} so'm</b>\n\n"

    matn += f"💰 <b>Ombor jami qiymati: {jami_qiymat:,.0f} so'm</b>"

    await message.answer(matn, parse_mode="HTML")


# ============================================================
# 💰 SOTUV QO'SHISH
# ============================================================
@dp.message(F.text == "💰 Sotuv qo'shish")
async def sotuv_start(message: Message, state: FSMContext):
    s = tekshir(message)
    if not s:
        await message.answer("Avval /start bosib kiring.")
        return

    mahsulotlar = [m for m in fdb.ombor_ol(s["farm_id"]) if m.get("turi") in ("Tuxum", "ZotTuxum", "Gosht")]
    if not mahsulotlar:
        await message.answer("⚠️ Omborda sotiladigan mahsulot yo'q (tuxum/zot tuxum/go'sht).")
        return

    # Mahsulotlarni tugma qilib ko'rsatish
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{m.get('nomi')} ({m.get('miqdor')} {m.get('birlik')})",
                              callback_data=f"sot_{m['id']}")]
        for m in mahsulotlar
    ])
    await state.set_state(SotuvQosh.mahsulot)
    await message.answer("Qaysi mahsulotni sotasiz?", reply_markup=kb)


@dp.callback_query(SotuvQosh.mahsulot, F.data.startswith("sot_"))
async def sotuv_mahsulot(call: CallbackQuery, state: FSMContext):
    s = sessions[call.from_user.id]
    mahsulot_id = call.data[4:]
    mahsulotlar = fdb.ombor_ol(s["farm_id"])
    m = next((x for x in mahsulotlar if x["id"] == mahsulot_id), None)
    if not m:
        await call.message.answer("Mahsulot topilmadi.")
        await state.clear()
        return

    await state.update_data(mahsulot_id=mahsulot_id, nomi=m.get("nomi"),
                            turi=m.get("turi"), mavjud=m.get("miqdor"),
                            birlik=m.get("birlik", "dona"), narx_ombor=m.get("narxi", 0))
    await call.message.answer(
        f"✅ {m.get('nomi')} (mavjud: {m.get('miqdor')} {m.get('birlik')})\n\n"
        f"Nechta sotasiz?", reply_markup=bekor_btn(),
    )
    await state.set_state(SotuvQosh.soni)
    await call.answer()


@dp.message(SotuvQosh.soni)
async def sotuv_soni(message: Message, state: FSMContext):
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor qilindi.", reply_markup=asosiy_menu())
        return
    try:
        soni = float(message.text.replace(",", "."))
    except ValueError:
        await message.answer("Raqam kiriting.")
        return

    data = await state.get_data()
    if soni > data["mavjud"]:
        await message.answer(f"⚠️ Omborda faqat {data['mavjud']} {data['birlik']} bor. Kamroq kiriting.")
        return

    await state.update_data(soni=soni)
    await message.answer(f"Narxi qancha? (1 {data['birlik']} uchun so'm)")
    await state.set_state(SotuvQosh.narxi)


@dp.message(SotuvQosh.narxi)
async def sotuv_narxi(message: Message, state: FSMContext):
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor qilindi.", reply_markup=asosiy_menu())
        return
    try:
        narxi = float(message.text.replace(",", "."))
    except ValueError:
        await message.answer("Raqam kiriting.")
        return

    await state.update_data(narxi=narxi)
    await message.answer("Xaridor ismi? (yoki '-' yozing)")
    await state.set_state(SotuvQosh.xaridor)


@dp.message(SotuvQosh.xaridor)
async def sotuv_saqlash(message: Message, state: FSMContext):
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor qilindi.", reply_markup=asosiy_menu())
        return

    xaridor = "" if message.text.strip() == "-" else message.text.strip()
    data = await state.get_data()
    s = sessions[message.from_user.id]
    jami = data["soni"] * data["narxi"]

    # Sotuvni saqlash
    fdb.hujjat_qosh(s["farm_id"], "sotuv", {
        "turi": data["turi"], "nomi": data["nomi"],
        "soni": data["soni"], "narxi": data["narxi"], "jami": jami,
        "xaridorIsmi": xaridor, "sana": fdb._bugun(),
    })
    # Ombordan ayirish
    fdb.ombordan_ayir(s["farm_id"], data["mahsulot_id"], data["soni"],
                      qayerga=f"Sotuv (Telegram){' — ' + xaridor if xaridor else ''}")

    await state.clear()
    await message.answer(
        f"✅ <b>Sotuv saqlandi!</b>\n\n"
        f"{data['nomi']}: {data['soni']:g} {data['birlik']}\n"
        f"Narx: {data['narxi']:,.0f} so'm\n"
        f"💰 Jami: <b>{jami:,.0f} so'm</b>",
        reply_markup=asosiy_menu(), parse_mode="HTML",
    )


# ============================================================
# 💸 HARAJAT QO'SHISH
# ============================================================
HARAJAT_TURLARI = ["Yem", "Dorilar", "To'lovlar", "Uskunalar", "Qurilish", "Boshqa"]


@dp.message(F.text == "💸 Harajat qo'shish")
async def harajat_start(message: Message, state: FSMContext):
    s = tekshir(message)
    if not s:
        await message.answer("Avval /start bosib kiring.")
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, callback_data=f"har_{t}")]
        for t in HARAJAT_TURLARI
    ])
    await state.set_state(HarajatQosh.turi)
    await message.answer("Harajat turi?", reply_markup=kb)


@dp.callback_query(HarajatQosh.turi, F.data.startswith("har_"))
async def harajat_turi(call: CallbackQuery, state: FSMContext):
    turi = call.data[4:]
    await state.update_data(turi=turi)
    await call.message.answer(f"✅ {turi}\n\nSumma qancha? (so'm)", reply_markup=bekor_btn())
    await state.set_state(HarajatQosh.summa)
    await call.answer()


@dp.message(HarajatQosh.summa)
async def harajat_summa(message: Message, state: FSMContext):
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor qilindi.", reply_markup=asosiy_menu())
        return
    try:
        summa = float(message.text.replace(",", "").replace(" ", ""))
    except ValueError:
        await message.answer("Raqam kiriting.")
        return

    await state.update_data(summa=summa)
    await message.answer("Izoh? (yoki '-' yozing)")
    await state.set_state(HarajatQosh.izoh)


@dp.message(HarajatQosh.izoh)
async def harajat_saqlash(message: Message, state: FSMContext):
    if message.text == "❌ Bekor qilish":
        await state.clear()
        await message.answer("Bekor qilindi.", reply_markup=asosiy_menu())
        return

    izoh = "" if message.text.strip() == "-" else message.text.strip()
    data = await state.get_data()
    s = sessions[message.from_user.id]

    fdb.hujjat_qosh(s["farm_id"], "harajatlar", {
        "turi": data["turi"], "summa": data["summa"],
        "izoh": izoh, "sana": fdb._bugun(),
    })

    await state.clear()
    await message.answer(
        f"✅ <b>Harajat saqlandi!</b>\n\n"
        f"{data['turi']}: <b>{data['summa']:,.0f} so'm</b>"
        f"{chr(10) + 'Izoh: ' + izoh if izoh else ''}",
        reply_markup=asosiy_menu(), parse_mode="HTML",
    )


# ============================================================
# Noma'lum xabar
# ============================================================
@dp.message()
async def boshqa(message: Message):
    if tekshir(message):
        await message.answer("Menyudan tanlang 👇", reply_markup=asosiy_menu())
    else:
        await message.answer("Kirish uchun /start bosing.")


# ============================================================
# ISHGA TUSHIRISH
# ============================================================
async def main():
    global MAIN_LOOP
    MAIN_LOOP = asyncio.get_running_loop()

    fdb.init_firebase()
    logging.info("Firebase ulandi. Bot ishga tushdi...")

    # Bot qayta ishga tushganda oldingi ulanishlarni tiklaymiz (xabarnoma uzilmasin)
    try:
        for u in fdb.bot_ulanishlar_ol():
            chat_id = u.get("chatId")
            farm_id = u.get("farmId")
            if not chat_id or not farm_id:
                continue
            sessions[chat_id] = {
                "farm_id": farm_id,
                "farm_nomi": u.get("farmNomi", "Ferma"),
                "uid": u.get("uid"),
            }
            tinglashni_boshlash(chat_id, farm_id)
        logging.info(f"{len(faol_tinglovchilar)} ta ulanish tiklandi.")
    except Exception as e:
        logging.error(f"Ulanishlarni tiklashda xato: {e}")

    # Kunlik jamlanma hisobot siklini fonda ishga tushirish
    asyncio.create_task(kunlik_hisobot_loop())

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
