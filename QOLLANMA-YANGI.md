# 🤖 Bot Yangilanishlari — Xabarnomalar va Ombor

## Nima o'zgardi

### 0. 👷 Ishchi kirish (YANGI!)
Endi `/start` bosganda **Egasi** yoki **Ishchi** tanlash tugmalari chiqadi:
- **Egasi** — email/parol bilan (avvalgidek), to'liq menyu, xabarnomalar oladi
- **Ishchi** — login/parol bilan (saytda yaratilgan ishchi), faqat **ruxsat berilgan** bo'limlarni ko'radi

Ishchi uchun menyu **dinamik** — masalan faqat "Ombor" va "Harajat" ruxsati bo'lsa, faqat o'sha 2 ta tugma ko'rinadi. Ruxsatsiz bo'limga urinsa: "⛔ Sizda bu bo'limga ruxsat yo'q."

⚠️ **Eslatma:** Xabarnomalar hali ham faqat **egasiga** boradi (ishchilarga emas — avvalgi qaror bo'yicha).

### 2. 🔗 Zanjir kuzatuvi (Inkubator → Brooder → Osish → Yetilish → Tuxum/Zot)
Endi bu bo'limlarda ham o'zgarish bo'lsa xabar keladi:
- 🥚 Inkubatorga tuxum qo'yilganda (tashqaridan narxi bilan, yoki ombordan)
- 🐣 Inkubatordan jo'ja chiqarilganda
- ➕➖ Brooder/O'sish/Yetilish/Tuxum/Zot xonalarida son ortsa yoki kamaysa (masalan sotilganda, o'tkazilganda, nobud bo'lganda)

⚠️ **Eslatma:** Sotuv bo'lganda **2 ta xabar** kelishi mumkin — biri umumiy "Yangi sotuv!" (qancha so'mga), ikkinchisi xonadagi son o'zgargani haqida. Bu ortiqcha emas, ikkalasi turli tafsilot beradi.

⚠️ Bu kuzatuv **taxminiy** ishlaydi — masalan "Inkubator 1 dan Brooder 1-1 ga chiqarildi" kabi bitta jumla o'rniga, ba'zan 2 ta alohida xabar (chiqdi + keldi) kelishi mumkin.

### 3. 📦 Ombor ko'rinishi yaxshilandi
- Kasr sonlar to'g'ri ko'rinadi (0.5 kg endi 1 ga aylanmaydi)
- Har mahsulot uchun: miqdor × narx = jami qiymat
- Pastda umumiy "Ombor jami qiymati"

### 2. 🔔 Real-time xabarnomalar (YANGI!)
Endi botga kirgan ferma egasiga **darhol** xabar keladi:
- 📥 Omborga kirim tushganda (masalan yem sotib olinganda)
- 📤 Ombordan chiqim bo'lganda (yem/dori berilganda)
- 💰 Yangi sotuv qilinganda
- 💸 Yangi harajat kiritilganda

Bu o'zgarishlar **saytda, Flutter ilovada yoki botning o'zida** qilinishidan qat'iy nazar ishlaydi — chunki barchasi bitta Firebase bazasini kuzatadi.

### 3. 🌙 Kunlik kechqurungi hisobot (YANGI!)
Har kuni soat **21:00** da (Toshkent vaqti) o'sha kunlik barcha harakatlar jamlanib, bitta xabar sifatida yuboriladi:
- Kirim/chiqim ro'yxati va qiymati
- Sotuvlar ro'yxati
- Harajatlar ro'yxati
- Kunlik sof foyda

Agar o'sha kuni hech qanday harakat bo'lmasa — xabar yuborilmaydi.

---

## ⚠️ Muhim: Faqat SIZ (ferma egasi) xabarnoma olasiz

Botga kim login qilsa, o'sha xabarnoma oladi. Hozircha faqat egasi login qila oladi (ishchi login funksiyasi botda yo'q).

---

## Texnik ma'lumot

- Xabarnomalar Firestore'ning **real-time watch** funksiyasi orqali ishlaydi
- Bot qayta ishga tushganda (Railway qayta deploy qilganda) ham, oldingi ulanishlar **avtomatik tiklanadi**
- Yangi Firestore kolleksiyasi: `botUlanish` (chat_id ↔ farm_id bog'lanishi uchun, xabarnoma yo'naltirish maqsadida)

---

## O'rnatish

1. `bot.py` va `firebase_db.py` ni almashtiring
2. `requirements.txt` ni ham yangilang (tzdata qo'shildi — vaqt zonasi uchun)
3. GitHub'ga yuklang, Railway avtomatik qayta deploy qiladi

---

## Sinash

1. Botga kiring (`/start`)
2. Saytda yoki ilovada birror harakat qiling (masalan yem bering)
3. Bir necha soniyada botdan xabar kelishi kerak ✅
4. Kechqurun soat 21:00 da kunlik hisobot kelishini kuting (yoki test uchun `KUNLIK_SOAT` ni bot.py da hozirgi soatga o'zgartirib sinab ko'rishingiz mumkin)
