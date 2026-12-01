/**
 * ============================================================
 * KrishiMitra AI
 * PublicText.js
 *
 * What FARMERS see at the top of each form (title + intro), kept short
 * and neutral, separate from the INTERNAL Drive file name that only the
 * owner sees ("🌾 KrishiMitra AI | ..."). The scripts find forms by that
 * Drive name, so it must not change.
 *
 * Consent questions (in definitions/*) are deliberately NOT softened:
 * farmers must still be told how their data is used.
 *
 *   applyPublicText()  — update title + intro of the EXISTING forms
 *                        (questions and responses are untouched)
 * ============================================================
 */

const FORM_TEXT = {

  registration: {
    driveName: "🌾 KrishiMitra AI | शेतकरी नोंदणी | Farmer Registration",
    title: "🍇 शेतकरी नोंदणी | Farmer Registration",
    description:
`नमस्कार! 🙏
हे द्राक्ष बागायतदारांसाठी सर्वेक्षण आहे. हा फॉर्म एकदाच भरा.
आपली माहिती संशोधनासाठी वापरली जाईल आणि गोपनीय ठेवली जाईल.
माहितीचा वापर कसा होईल ते फॉर्मच्या शेवटी संमतीच्या प्रश्नात दिले आहे.
📱 पुढील सर्व फॉर्ममध्ये हाच मोबाईल नंबर वापरा.
📷 फोटोचे प्रश्न ऐच्छिक आहेत.

Hello! This is a survey for grape farmers. Please fill this form once.
Your answers will be used for research and kept confidential.
The consent question at the end explains how the data is used.
Use this same mobile number in all later forms. Photo questions are optional.`
  },

  weekly: {
    driveName: "🌾 KrishiMitra AI | साप्ताहिक शेती निरीक्षण | Weekly Farm Observation",
    title: "🍇 साप्ताहिक बाग निरीक्षण | Weekly Vineyard Observation",
    description:
`हा फॉर्म दर आठवड्याला भरा.
📱 नोंदणीच्या वेळी दिलेलाच मोबाईल नंबर वापरा.
आपली माहिती गोपनीय ठेवली जाईल. 📷 फोटोचे प्रश्न ऐच्छिक आहेत.

Please fill this form once every week, using the same mobile number as your registration.
Your answers are kept confidential. Photo questions are optional.`
  },

  harvest: {
    driveName: "🌾 KrishiMitra AI | काढणी अहवाल | Harvest Report",
    title: "🍇 काढणी अहवाल | Harvest Report",
    description:
`हा फॉर्म काढणी झाल्यानंतर भरा.
📱 नोंदणीच्या वेळी दिलेलाच मोबाईल नंबर वापरा.
आपली माहिती गोपनीय ठेवली जाईल. 📷 फोटोचे प्रश्न ऐच्छिक आहेत.

Please fill this form after your harvest, using the same mobile number as your registration.
Your answers are kept confidential. Photo questions are optional.`
  }

};


/** Internal Drive file name of a form (what the scripts match on). */
function getDriveName_(form) {

  return DriveApp.getFileById(form.getId()).getName();

}


/** "registration" | "weekly" | "harvest" | null, from the internal Drive name. */
function formKind_(form) {

  const name = getDriveName_(form);
  const kinds = Object.keys(FORM_TEXT);

  for (let i = 0; i < kinds.length; i++) {
    if (name === FORM_TEXT[kinds[i]].driveName) return kinds[i];
  }
  return null;

}


/** Set farmer-facing title + intro, and pin the internal Drive name. */
function setPublicText_(form, kind) {

  const t = FORM_TEXT[kind];

  form.setTitle(t.title);
  form.setDescription(t.description);

  // setTitle may rename the Drive file in some cases; always restore the internal name.
  DriveApp.getFileById(form.getId()).setName(t.driveName);

}


/** Update title + intro on every existing KrishiMitra form (all copies). */
function applyPublicText() {

  const forms = findKrishiMitraForms();
  let updated = 0;

  forms.forEach(function (form) {

    const kind = formKind_(form);

    if (!kind) {
      Logger.log("– skipped (unknown form): %s", getDriveName_(form));
      return;
    }

    setPublicText_(form, kind);
    updated++;
    Logger.log("✔ %s  →  farmers now see: \"%s\"", FORM_TEXT[kind].driveName, FORM_TEXT[kind].title);

  });

  Logger.log("Updated %s form(s). Questions and responses were not changed.", updated);

}
