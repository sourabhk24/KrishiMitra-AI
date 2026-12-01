# 🌾 KrishiMitra AI - Google Forms Module

## Overview

The **Google Forms Module** is responsible for collecting structured agricultural data from farmers for the KrishiMitra AI platform.

The collected data will be used for:

- 🌱 AI Model Training
- 📊 Farm Analytics
- 🤖 Recommendation Engine
- 📡 IoT Device Integration
- 📱 Flutter Mobile Application
- 🌦 Weather-based Decision Support
- 🌾 Yield Prediction
- 🐛 Disease Detection

This module is designed using a **configuration-driven architecture**, allowing new forms to be created by simply defining question objects without modifying the core builder.

---

# Folder Structure

```
google_forms/

├── Builder.js
├── Constants.js
├── Validators.js
├── FormUtils.js

├── FarmerRegistration.js
├── WeeklyObservation.js
├── HarvestReport.js

├── definitions/
│   ├── FarmerQuestions.js
│   ├── WeeklyQuestions.js
│   └── HarvestQuestions.js

└── README.md
```

---

# Architecture

```
Question Definitions
        │
        ▼
 Builder.js
        │
        ▼
 Google Forms
        │
        ▼
 Google Sheets
        │
        ▼
 Backend (FastAPI)
        │
        ▼
 PostgreSQL Database
        │
        ▼
 AI Models
```

---

# File Descriptions

## Builder.js

Core engine responsible for dynamically generating Google Forms.

Supported Question Types:

- section
- text
- paragraph
- dropdown
- checkbox
- multipleChoice
- phone
- email
- pincode
- date
- number
- scale
- rating
- yesno
- drive

---

## Constants.js

Contains reusable constant values such as:

- Districts
- Crops
- Soil Types
- Irrigation Methods
- Water Sources
- Languages
- Farm Ownership
- Smart Farming Features

These constants are shared across all forms.

---

## Validators.js

Contains reusable validation functions.

Examples:

- Mobile Number Validation
- PIN Code Validation
- Email Validation
- Number Validation
- Currency Validation
- Soil pH Validation
- GPS Validation
- Google Drive Link Validation

---

## FormUtils.js

Reusable helper functions for:

- Creating Forms
- Creating Sections
- Adding Questions
- Printing URLs
- Standard Descriptions
- Consent Sections

---

## FarmerRegistration.js

Entry point for creating the Farmer Registration Form.

Example:

```javascript
createFarmerRegistration();
```

---

## WeeklyObservation.js

Creates the Weekly Crop Observation Form.

Example:

```javascript
createWeeklyObservationForm();
```

---

## HarvestReport.js

Creates the Harvest Report Form.

Example:

```javascript
createHarvestReportForm();
```

---

# Question Definitions

All questions are stored separately inside:

```
definitions/
```

This keeps the Builder generic and reusable.

Example:

```javascript
{
    field: "farmer_name",
    type: "text",
    title: "Farmer Name",
    required: true
}
```

---

# Development Workflow

## 1. Clone Repository

```bash
git clone <repository-url>
```

---

## 2. Install clasp

```bash
npm install -g @google/clasp
```

---

## 3. Login

```bash
clasp login
```

---

## 4. Push Code

```bash
clasp push
```

---

## 5. Open Apps Script

Select one of the following functions:

```
createFarmerRegistration()

createWeeklyObservationForm()

createHarvestReportForm()
```

Click **Run**.

---

# Sharing / Opening / Closing the Survey

`CloseForms.js` + `ShareForms.js` (run from the Apps Script editor after `clasp push`):

```
applyPublicText()         // set the short, neutral farmer-facing title + intro (PublicText.js)
listKrishiMitraForms()    // status, response counts, SHARE link + edit link of every form
reopenKrishiMitraForms()  // start accepting responses
printFarmerMessage()      // ready-to-send WhatsApp message: Registration + Weekly links
printHarvestMessage()     // harvest-form message (send after harvest season)
printWeeklyReminder()     // short weekly nudge with the weekly-form link
closeKrishiMitraForms()   // stop accepting responses (bilingual closed message)
checkLiveForms()          // read-only: does each live form match definitions/*?
replaceWeeklyForm()       // rebuild Weekly from its definition, close the old copy
replaceRegistrationForm() // rebuild Registration from its definition, close the old copy
```

**Live forms must match `definitions/`.** The backend import
(`python -m app.ingest`, see `backend/README.md`) matches CSV columns to the
definitions by question title, so a live form built from older code can't
be imported. `checkLiveForms()` lists any differences. In Dec 2026 it showed
that the live Weekly and Harvest forms were still the old hard-coded
versions; Registration matched.

**Weekly form (Dec 2026):** a short core form, about 18 questions:
registration mobile number (the join key; farmers can't know their Farmer
ID), last pruning date and type (copied into the backend's `prunings` for
the risk engine), grape growth stage, diseases and pests seen, sprays,
rain, irrigation and consent.

**Registration form (Dec 2026): short, grapes only.** 14 questions:
name, mobile, WhatsApp (if different), village, taluka, district, vineyard
location, vineyard area, main grape variety (`GRAPE_VARIETIES` in
`constants.js`), irrigation, soil type, main problem, preferred language
and consent. The location help text asks for the "lat, long" numbers from
a long-press in Google Maps, because short `maps.app.goo.gl` share links
carry no coordinates. The longer research questions were dropped; their
database columns stay, empty, and `main_crop` defaults to grapes.

**Replacing a live form** (`ReplaceForms.js`): `replaceWeeklyForm()` /
`replaceRegistrationForm()` build a new form from the definition and close
the old one with a message pointing to the new link. They refuse to run if
an old copy has responses, and do nothing if the newest copy already
matches. Then run `printFarmerMessage()` and send the new message.

**Two names per form:** farmers see the public title from `PublicText.js`
(e.g. "🍇 शेतकरी नोंदणी | Farmer Registration"). The Drive file keeps the
internal name ("🌾 KrishiMitra AI | …"), which the scripts use to find the
forms, so don't rename the Drive files. Consent questions are intentionally
unchanged.

Share only the `forms.gle` SHARE links, never the `/edit` links. If a form
was created more than once, `listKrishiMitraForms()` marks the newest
copy; share only that one.

Forms are matched by the `🌾 KrishiMitra AI |` title prefix in Drive.

---

# Naming Convention

Question fields follow snake_case.

Example:

```
farmer_name

mobile_number

soil_type

farm_area

crop_name
```

These names are later mapped directly to the PostgreSQL database.

---

# Supported Languages

Current:

- English
- Marathi

Future:

- Hindi
- Kannada
- Telugu
- Tamil
- Gujarati

---

# Future Improvements

- Conditional Questions
- Dynamic Branching
- Multi-language Switching
- JSON Question Definitions
- AI-assisted Form Generation
- Automatic Database Mapping
- Google Sheets Synchronization
- Sensor Configuration Forms

---

# Sprint Status

## Sprint 1

- Dynamic Form Builder
- Farmer Registration Form
- Weekly Observation Form
- Harvest Report Form
- Validation Engine
- Constants Module
- Helper Utilities
- Apps Script Integration
- clasp Integration

Status:

✅ Completed

---

## Sprint 2

- PostgreSQL Database
- FastAPI Backend
- REST APIs
- Authentication
- Raspberry Pi Integration

Status:

🚧 In Progress

---

# Contributors

KrishiMitra AI Team

Project Goal:

Empowering farmers with Artificial Intelligence, IoT, and Data-driven Agriculture.

---

# License

This project is licensed under the MIT License.