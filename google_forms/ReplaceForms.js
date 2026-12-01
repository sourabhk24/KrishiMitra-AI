/**
 * ============================================================
 * KrishiMitra AI
 * ReplaceForms.js
 *
 * Rebuilds a live form from its definitions/* file when the questions
 * change, and closes the old copy with a message pointing to the new
 * link. Used in Dec 2026 for:
 *   replaceWeeklyForm()        — the live form was an old hard-coded
 *                                version (13 questions, no mobile number)
 *   replaceRegistrationForm()  — crop section made grape-only
 * Then run printFarmerMessage() for the new message to send farmers.
 *
 * Old forms are closed, not deleted. A replace refuses to run if an old
 * copy has responses, and does nothing if the newest copy already
 * matches the definition (so a second run is harmless).
 * ============================================================
 */

function replaceWeeklyForm() {

  replaceForm_("weekly", WEEKLY_QUESTIONS, createWeeklyObservationForm);

}


function replaceRegistrationForm() {

  replaceForm_("registration", FARMER_QUESTIONS, createFarmerRegistration);

}


function replaceForm_(kind, questions, create) {

  const forms = findKrishiMitraForms();
  const newest = newestFormOfKind_(forms, kind);

  if (newest) {
    const diff = compareWithDefinition_(newest, questions);
    if (!diff.missing.length && !diff.extra.length) {
      Logger.log("The newest %s form already matches the definition. Nothing changed.", kind);
      Logger.log("SHARE link: %s", getShareLink_(newest));
      return;
    }
  }

  const old = forms.filter(function (f) { return formKind_(f) === kind; });
  const answered = old.filter(function (f) { return f.getResponses().length > 0; });
  if (answered.length) {
    Logger.log("An old %s form already has responses. Nothing changed.", kind);
    answered.forEach(function (f) {
      Logger.log("   %s responses: %s", String(f.getResponses().length), f.getEditUrl());
    });
    Logger.log("Download those responses first, then decide how to handle them.");
    return;
  }

  const form = create();
  const link = getShareLink_(form);

  old.forEach(function (f) {
    f.setCustomClosedFormMessage(
`हा फॉर्म बदलला आहे. कृपया नवीन फॉर्म वापरा:
${link}

This form has moved. Please use the new form:
${link}`)
      .setAcceptingResponses(false);
  });

  Logger.log("");
  Logger.log("New %s form: %s", kind, link);
  Logger.log("Closed %s old %s form(s); they now point farmers to the new link.", String(old.length), kind);
  Logger.log("Next: run printFarmerMessage() and send the new message.");

}
