# 🤖 Ferma Telegram Bot — O'rnatish Qo'llanmasi

Bu bot sizning ferma saytingiz bilan **bir xil Firebase bazaga** ulanadi.
Botda qilingan sotuv/harajat saytda ham ko'rinadi va aksincha.

---

## 1-QADAM: Telegram bot tokeni olish

1. Telegram da **@BotFather** ni oching
2. `/newbot` yozing
3. Bot nomini bering: masalan `Mening Fermam`
4. Username bering: masalan `mening_ferma_bot` (oxiri `bot` bilan tugashi shart)
5. BotFather sizga **TOKEN** beradi — uni saqlang:
   ```
   7123456789:AAF...xyz
   ```

---

## 2-QADAM: Firebase Service Account olish

Bot bazaga kirishi uchun maxsus kalit kerak:

1. Firebase Console → ⚙️ (yuqori chap) → **Project settings**
2. **Service accounts** tab ni bosing
3. **Generate new private key** tugmasini bosing
4. JSON fayl yuklanadi — uni saqlang (masalan `serviceAccount.json`)

---

## 3-QADAM: Firebase API Key

1. Firebase Console → ⚙️ → **Project settings** → **General**
2. Pastda "Your apps" da `apiKey` ni nusxalang
   (yoki saytingizdagi `config.js` dan oling — bizda allaqachon bor:
   `AIzaSyBgTHASWfTSu9JXgln487rqMHL28PQbOYI`)

---

## 4-QADAM: GitHub ga yuklash

1. GitHub da **yangi repository** yarating (masalan `ferma-bot`)
2. Bu papkadagi hamma fayllarni yuklang:
   - `bot.py`
   - `firebase_db.py`
   - `requirements.txt`
   - `railway.json`
   - `.gitignore`

⚠️ **MUHIM:** `serviceAccount.json` va `.env` ni GitHub ga **YUKLAMANG** (maxfiy).

---

## 5-QADAM: Railway ga deploy

1. Railway → **New Project** → **Deploy from GitHub repo** → `ferma-bot` ni tanlang
2. Deploy boshlanadi, lekin xato beradi (chunki tokenlar yo'q) — bu normal
3. Loyiha → **Variables** tab → quyidagi 3 ta o'zgaruvchini qo'shing:

   | Nomi | Qiymati |
   |------|---------|
   | `BOT_TOKEN` | BotFather bergan token |
   | `FIREBASE_API_KEY` | Firebase apiKey |
   | `FIREBASE_SERVICE_ACCOUNT` | serviceAccount.json faylining **butun matni** (ochib, hammasini nusxalang) |

4. Saqlang → Railway avtomatik qayta deploy qiladi

---

## 6-QADAM: Sinab ko'rish

1. Telegram da botingizni oching
2. `/start` bosing
3. Ferma egasining **email va parolini** kiriting (saytdagidek)
4. Menyu ochiladi:
   - 📊 Hisobot
   - 📦 Ombor
   - 💰 Sotuv qo'shish
   - 💸 Harajat qo'shish

---

## ❓ Muammolar

**"Email yoki parol noto'g'ri":**
- Saytda ro'yxatdan o'tgan email/parolni ishlating

**Bot javob bermayapti:**
- Railway → loyiha → **Deployments** → loglarни ko'ring
- `BOT_TOKEN` to'g'ri kiritilganini tekshiring

**"Ferma topilmadi":**
- Avval saytda ferma yarating, keyin botda kiring

---

## 🔒 Xavfsizlik

- Bot har bir foydalanuvchidan email/parol so'raydi
- Faqat to'g'ri kirgan odam ferma ma'lumotini ko'radi
- Parol xabari avtomatik o'chiriladi
