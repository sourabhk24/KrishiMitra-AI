/**
 * ============================================================
 * KrishiMitra AI
 * CloseForms.js
 *
 * Ends the P0 survey phase: stops the live KrishiMitra forms from
 * accepting new responses. Already-collected responses and the
 * linked Google Sheets are NOT touched — this only flips
 * "Accepting responses" off and shows a bilingual closed message.
 *
 * Forms are found by title prefix in the owner's Drive (form IDs are
 * not stored anywhere because createKrishiMitraForm() makes a new
 * form on every run — so duplicates from re-runs are closed too).
 *
 * Usage (Apps Script editor):
 *   listKrishiMitraForms()    — status + SHARE links of every form (changes nothing)
 *   closeKrishiMitraForms()   — stop accepting responses
 *   reopenKrishiMitraForms()  — start accepting responses again
 *   (see ShareForms.js for the ready-to-send farmer message)
 * ============================================================
 */

const KRISHIMITRA_FORM_TITLE_PREFIX = "🌾 KrishiMitra AI |";

const KRISHIMITRA_CLOSED_MESSAGE =
`हे सर्वेक्षण आता बंद झाले आहे. आपल्या सहभागाबद्दल धन्यवाद!

This survey is now closed. Thank you for taking part!`;


/**
 * Returns every Google Form in Drive whose title starts with the
 * KrishiMitra prefix (skips trashed files).
 */
function findKrishiMitraForms() {

  const forms = [];

  const files = DriveApp.getFilesByType(MimeType.GOOGLE_FORMS);

  while (files.hasNext()) {

    const file = files.next();

    if (file.isTrashed()) continue;

    if (file.getName().indexOf(KRISHIMITRA_FORM_TITLE_PREFIX) !== 0) continue;

    forms.push(FormApp.openById(file.getId()));

  }

  return forms;
}


function logFormStatus_(form) {

  Logger.log(
    "%s | accepting=%s | responses=%s | %s",
    form.getTitle(),
    form.isAcceptingResponses(),
    form.getResponses().length,
    form.getEditUrl()
  );

}


/**
 * Short link for respondents (https://forms.gle/...). Falls back to the
 * long /viewform link if shortening fails.
 */
function getShareLink_(form) {

  const published = form.getPublishedUrl();

  try {
    return form.shortenFormUrl(published);
  } catch (e) {
    return published;
  }

}


function getCreatedDate_(form) {

  return DriveApp.getFileById(form.getId()).getDateCreated();

}


/**
 * Lists every KrishiMitra form with its SHARE link (for farmers) and EDIT
 * link (for you only). Copies with the same title (from re-running a
 * create* function) are grouped; the newest copy is marked as the one to share.
 */
function listKrishiMitraForms() {

  const forms = findKrishiMitraForms();

  Logger.log("Found %s KrishiMitra form(s).", forms.length);

  // Group by INTERNAL Drive name (stable); the farmer-facing title may differ.
  const byName = {};
  forms.forEach(function (form) {
    const name = getDriveName_(form);
    (byName[name] = byName[name] || []).push(form);
  });

  Object.keys(byName).sort().forEach(function (name) {

    const copies = byName[name].sort(function (a, b) {
      return getCreatedDate_(b) - getCreatedDate_(a);
    });

    Logger.log("");
    Logger.log("==== %s ====", name);
    if (copies.length > 1) {
      Logger.log("⚠ %s copies exist. Share ONLY the newest one.", copies.length);
    }

    copies.forEach(function (form, i) {
      Logger.log("%s", i === 0 ? "[NEWEST: share this one]" : "[older copy: do not share]");
      Logger.log("   farmers see title   : %s", form.getTitle());
      Logger.log("   accepting responses : %s", form.isAcceptingResponses() ? "YES" : "NO (run reopenKrishiMitraForms)");
      Logger.log("   responses so far    : %s", form.getResponses().length);
      Logger.log("   created             : %s", getCreatedDate_(form));
      Logger.log("   SHARE link (farmers): %s", getShareLink_(form));
      Logger.log("   edit link (you only): %s", form.getEditUrl());
    });

  });

}


/** Stops all KrishiMitra forms from accepting new responses. */
function closeKrishiMitraForms() {

  const forms = findKrishiMitraForms();

  forms.forEach(function (form) {

    form
      .setCustomClosedFormMessage(KRISHIMITRA_CLOSED_MESSAGE)
      .setAcceptingResponses(false);

    logFormStatus_(form);

  });

  Logger.log("Closed %s form(s).", forms.length);

}


/** Undo: re-opens all KrishiMitra forms. */
function reopenKrishiMitraForms() {

  const forms = findKrishiMitraForms();

  forms.forEach(function (form) {

    form.setAcceptingResponses(true);

    logFormStatus_(form);

  });

  Logger.log("Re-opened %s form(s).", forms.length);

}
