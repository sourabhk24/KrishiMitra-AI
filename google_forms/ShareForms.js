/**
 * ============================================================
 * KrishiMitra AI
 * ShareForms.js
 *
 * Builds the ready-to-send WhatsApp messages for farmers, with the
 * real short links filled in. Run from the Apps Script editor and copy
 * the text from the execution log:
 *
 *   printFarmerMessage()   — first message: Registration + Weekly (send now)
 *   printWeeklyReminder()  — short weekly nudge (weekly form only)
 *   printHarvestMessage()  — harvest form only (send after harvest season)
 *
 * Uses the NEWEST copy of each form and only checks the forms that are in
 * the message (a closed Harvest form doesn't block the first message).
 * Kept deliberately short and neutral: it asks for the data and says
 * how it is handled, without describing the project. The forms themselves
 * still show the full consent text.
 * ============================================================
 */

/** Newest form of `kind` (matched by internal Drive name, see PublicText.js), or null. */
function newestFormOfKind_(forms, kind) {

  const matches = forms.filter(function (f) {
    return formKind_(f) === kind;
  });
  if (matches.length === 0) return null;

  return matches.sort(function (a, b) {
    return getCreatedDate_(b) - getCreatedDate_(a);
  })[0];

}


/**
 * Share links for the given kinds, e.g. ["registration", "weekly"].
 * Returns { ok, registration: {form, link}, ... }; logs any problem.
 */
function getShareLinks_(kinds) {

  const forms = findKrishiMitraForms();
  const out = { ok: true };

  kinds.forEach(function (kind) {

    const form = newestFormOfKind_(forms, kind);
    const label = FORM_TEXT[kind].title;

    if (!form) {
      Logger.log("✘ No '%s' form found in your Drive.", label);
      out.ok = false;
      return;
    }
    if (!form.isAcceptingResponses()) {
      Logger.log("✘ '%s' is NOT accepting responses. Run reopenKrishiMitraForms() first.", label);
      out.ok = false;
    }
    if (form.getTitle() !== FORM_TEXT[kind].title) {
      Logger.log("⚠ '%s' still shows its old title to farmers. Run applyPublicText() first.", label);
      out.ok = false;
    }
    out[kind] = { form: form, link: getShareLink_(form) };

  });

  return out;

}


function logMessage_(L, message) {

  Logger.log("");
  Logger.log(L.ok ? "✔ Ready. Copy everything between the lines:" : "⚠ Fix the problems above before sending.");
  Logger.log("------------------------------------------------------------");
  Logger.log(message);
  Logger.log("------------------------------------------------------------");

}


/** First message to farmers: Registration (once) + Weekly observation (every week). */
function printFarmerMessage() {

  const L = getShareLinks_(["registration", "weekly"]);
  if (!L.registration || !L.weekly) return;

  logMessage_(L,
`नमस्कार 🙏

द्राक्ष बागायतदारांसाठी एक सर्वेक्षण आहे. कृपया खालील फॉर्म भरा.
आपली माहिती गोपनीय ठेवली जाईल.

1️⃣ शेतकरी नोंदणी (एकदाच भरा):
${L.registration.link}

2️⃣ बागेचे साप्ताहिक निरीक्षण (नोंदणीनंतर, दर आठवड्याला भरा):
${L.weekly.link}

📱 दोन्ही फॉर्ममध्ये एकच मोबाईल नंबर टाका.
📷 फोटोचे प्रश्न ऐच्छिक आहेत.

धन्यवाद!

---
Hello 🙏 This is a survey for grape farmers. Your information will be kept confidential.
1) Registration: fill once.  2) Weekly vineyard observation: fill every week after registering.
Please use the same mobile number in both forms. Photo questions are optional.`);

}


function printWeeklyReminder() {

  const L = getShareLinks_(["weekly"]);
  if (!L.weekly) return;

  logMessage_(L,
`नमस्कार 🙏 या आठवड्याचे बाग निरीक्षण भरायला विसरू नका:
${L.weekly.link}
(नोंदणीच्या वेळी दिलेलाच मोबाईल नंबर वापरा.)

Reminder: please fill this week's vineyard observation (same mobile number as before).`);

}


/** Send after the harvest season starts. */
function printHarvestMessage() {

  const L = getShareLinks_(["harvest"]);
  if (!L.harvest) return;

  logMessage_(L,
`नमस्कार 🙏 काढणी झाली असल्यास कृपया काढणी अहवाल भरा:
${L.harvest.link}
(नोंदणीच्या वेळी दिलेलाच मोबाईल नंबर वापरा. फोटोचे प्रश्न ऐच्छिक आहेत.)

If your harvest is done, please fill the harvest report (same mobile number as before; photo questions are optional).`);

}
