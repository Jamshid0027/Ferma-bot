"""
Firebase bilan ishlash moduli.
Bot va web ilova bir xil Firestore bazasini ishlatadi.
"""
import os
import json
import firebase_admin
from firebase_admin import credentials, firestore, auth as fb_auth

_db = None


def init_firebase():
    """Firebase ni ishga tushirish."""
    global _db
    if _db is not None:
        return _db

    # Service account ni environment variable yoki fayldan olish
    sa_json = os.getenv("FIREBASE_SERVICE_ACCOUNT")
    if sa_json:
        # Railway da: JSON matn sifatida environment variable da
        cred = credentials.Certificate(json.loads(sa_json))
    else:
        # Lokal: fayl sifatida
        cred = credentials.Certificate("serviceAccount.json")

    firebase_admin.initialize_app(cred)
    _db = firestore.client()
    return _db


def get_db():
    return _db if _db is not None else init_firebase()


# ============================================================
# FERMA MA'LUMOTLARI
# ============================================================

def fermalar_ol(owner_id):
    """Foydalanuvchining fermalarini olish."""
    db = get_db()
    docs = db.collection("farms").where("ownerId", "==", owner_id).stream()
    return [{"id": d.id, **d.to_dict()} for d in docs]


def kolleksiya_ol(farm_id, bolim):
    """Ferma ichidagi bo'lim ma'lumotlarini olish."""
    db = get_db()
    docs = db.collection("farms").document(farm_id).collection(bolim).stream()
    return [{"id": d.id, **d.to_dict()} for d in docs]


def hujjat_qosh(farm_id, bolim, data):
    """Bo'limga yangi yozuv qo'shish."""
    db = get_db()
    ref = db.collection("farms").document(farm_id).collection(bolim).add(data)
    return ref[1].id


def ombordan_ayir(farm_id, mahsulot_id, miqdor, qayerga=""):
    """Ombordan mahsulot ayirish + harakat yozish."""
    db = get_db()
    ref = db.collection("farms").document(farm_id).collection("ombor").document(mahsulot_id)
    snap = ref.get()
    if snap.exists:
        d = snap.to_dict()
        yangi_miqdor = max(0, (d.get("miqdor", 0)) - miqdor)
        ref.update({"miqdor": yangi_miqdor})
        # Harakat tarixi
        db.collection("farms").document(farm_id).collection("omborHarakat").add({
            "yonalish": "chiqim", "nomi": d.get("nomi"), "turi": d.get("turi"),
            "miqdor": miqdor, "birlik": d.get("birlik", "dona"),
            "qayerga": qayerga, "sana": _bugun(),
        })


# ============================================================
# HISOBOT
# ============================================================

def hisobot_ol(farm_id):
    """Daromad, harajat, foyda hisobi."""
    sotuvlar = kolleksiya_ol(farm_id, "sotuv")
    harajatlar = kolleksiya_ol(farm_id, "harajatlar")

    jami_daromad = sum(s.get("jami", 0) for s in sotuvlar)
    jami_harajat = sum(h.get("summa", 0) for h in harajatlar)
    foyda = jami_daromad - jami_harajat

    # Turlar bo'yicha
    daromad_turi = {}
    for s in sotuvlar:
        t = s.get("turi", "Boshqa")
        daromad_turi[t] = daromad_turi.get(t, 0) + s.get("jami", 0)

    harajat_turi = {}
    for h in harajatlar:
        t = h.get("turi", "Boshqa")
        harajat_turi[t] = harajat_turi.get(t, 0) + h.get("summa", 0)

    return {
        "daromad": jami_daromad, "harajat": jami_harajat, "foyda": foyda,
        "daromad_turi": daromad_turi, "harajat_turi": harajat_turi,
        "sotuv_soni": len(sotuvlar), "harajat_soni": len(harajatlar),
    }


def ombor_ol(farm_id):
    """Ombordagi mahsulotlar."""
    mahsulotlar = kolleksiya_ol(farm_id, "ombor")
    return [m for m in mahsulotlar if m.get("miqdor", 0) > 0]


def mahsulot_narxi_topish(farm_id, nomi, turi):
    """Mahsulotning hozirgi narxini topish (nomi+turi bo'yicha)."""
    db = get_db()
    docs = db.collection("farms").document(farm_id).collection("ombor") \
        .where("nomi", "==", nomi).where("turi", "==", turi).limit(1).stream()
    for d in docs:
        return d.to_dict().get("narxi", 0)
    return 0


# ============================================================
# BOT ULANISHI (chat_id <-> farm_id, xabarnomalar uchun)
# ============================================================

def bot_ulanish_saqla(chat_id, farm_id, farm_nomi, uid):
    """Foydalanuvchi botga kirganda ulanishni saqlaydi (xabarnoma yuborish uchun)."""
    db = get_db()
    db.collection("botUlanish").document(str(chat_id)).set({
        "chatId": chat_id, "farmId": farm_id, "farmNomi": farm_nomi, "uid": uid,
    })


def bot_ulanish_ochir(chat_id):
    """Foydalanuvchi chiqqanda ulanishni o'chiradi."""
    db = get_db()
    db.collection("botUlanish").document(str(chat_id)).delete()


def bot_ulanishlar_ol():
    """Hamma saqlangan bot ulanishlarini olish (bot qayta ishga tushganda)."""
    db = get_db()
    docs = db.collection("botUlanish").stream()
    return [d.to_dict() for d in docs]


def kunlik_harakatlar(farm_id, sana):
    """Berilgan sanadagi ombor harakati, sotuv va harajatlarni olish (kunlik hisobot uchun)."""
    db = get_db()

    def _sana_boyicha(bolim):
        docs = db.collection("farms").document(farm_id).collection(bolim) \
            .where("sana", "==", sana).stream()
        return [d.to_dict() for d in docs]

    return {
        "omborHarakat": _sana_boyicha("omborHarakat"),
        "sotuv": _sana_boyicha("sotuv"),
        "harajatlar": _sana_boyicha("harajatlar"),
    }


def ishchi_kirish(login, parol):
    """Ishchi login/parol orqali kirishini tekshiradi. Topilmasa None qaytaradi."""
    db = get_db()
    doc = db.collection("ishchiLogin").document((login or "").strip()).get()
    if not doc.exists:
        return None
    data = doc.to_dict()
    if data.get("parol") != parol:
        return None
    return data  # {login, parol, ism, lavozim, ruxsatlar, farmId, farmNomi}


def _bugun():
    from datetime import date
    return date.today().isoformat()
