/**
 * ============================================================
 * KrishiMitra AI
 * ShareForms.js
 *
 * Builds the ready-to-send WhatsApp messages for farmers, with the
 * real short links filled in. Run from the Apps Script editor and copy
 * the text from the execution log:
 *
 *   printFarmerMessage()   — first message: all three forms
 *   printWeeklyReminder()  — short weekly nudge (weekly form only)
 *
 * Uses the NEWEST copy of each form and warns if a form is not
 * accepting responses (run reopenKrishiMitraForms() first).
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


/** { registration: {form, link}, weekly: ..., harvest: ... }; logs problems. */
function getShareLinks_() {

  const forms = findKrishiMitraForms();
  const out = {};
  let ok = true;

  Object.keys(FORM_TEXT).forEach(function (kind) {

    const form = newestFormOfKind_(forms, kind);
    const label = FORM_TEXT[kind].title;

    if (!form) {
      Logger.log("✘ No '%s' form found in your Drive.", label);
      ok = false;
      return;
    }
    if (!form.isAcceptingResponses()) {
      Logger.log("✘ '%s' is NOT accepting responses. Run reopenKrishiMitraForms() first.", label);
      ok = false;
    }
    if (form.getTitle() !== FORM_TEXT[kind].title) {
      Logger.log("⚠ '%s' still shows its old title to farmers. Run applyPublicText() first.", label);
      ok = false;
    }
    out[kind] = { form: form, link: getShareLink_(form) };

  });

  out.ok = ok;
  return out;

}


function printFarmerMessage() {

  const L = getShareLinks_();
  if (!L.registration || !L.weekly || !L.harvest) return;

  const message =
`नमस्कार 🙏

द्राक्ष बागायतदारांसाठी एक सर्वेक्षण आहे. कृपया खालील फॉर्म भरा.
आपली माहिती गोपनीय ठेवली जाईल.

1️⃣ शेतकरी नोंदणी (एकदाच भरा):
${L.registration.link}

2️⃣ बागेचे साप्ताहिक निरीक्षण (दर आठवड्याला भरा):
${L.weekly.link}

3️⃣ काढणी अहवाल (काढणी झाल्यावर भरा):
${L.harvest.link}

📱 सर्व फॉर्ममध्ये एकच मोबाईल नंबर टाका.
📷 फोटोचे प्रश्न ऐच्छिक आहेत.

धन्यवाद!

---
Hello 🙏 This is a survey for grape farmers. Your information will be kept confidential.
1) Registration (once)  2) Weekly vineyard observation (every week)  3) Harvest report (after harvest)
Please use the same mobile number in every form. Photo questions are optional.`;

  Logger.log("");
  Logger.log(L.ok ? "✔ Ready. Copy everything between the lines:" : "⚠ Fix the problems above before sending.");
  Logger.log("------------------------------------------------------------");
  Logger.log(message);
  Logger.log("------------------------------------------------------------");

}


function printWeeklyReminder() {

  const L = getShareLinks_();
  if (!L.weekly) return;

  const message =
`नमस्कार 🙏 या आठवड्याचे बाग निरीक्षण भरायला विसरू नका:
${L.weekly.link}
(नोंदणीच्या वेळी दिलेलाच मोबाईल नंबर वापरा.)

Reminder: please fill this week's vineyard observation (same mobile number as before).`;

  Logger.log("");
  Logger.log("------------------------------------------------------------");
  Logger.log(message);
  Logger.log("------------------------------------------------------------");

}
