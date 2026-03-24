# N8N Sections Error Codepack (Project Trace)

## Error You Reported
- n8n node: Split Into Sections
- error: No valid sections found in config.sections

This codepack includes all project logic that controls where sections are defined, validated, stored, and sent to n8n.

---

## 1) Source of Truth: Major Section Schema
File: models/major.py

```python
class ReportSection(EmbeddedDocument):
    meta = {'strict': False}

    key = StringField(required=True)
    title = StringField(required=True)
    description = StringField(default='')

class Major(Document):
    ...
    reportSections = EmbeddedDocumentListField(ReportSection, default=list)
```

Meaning:
- Sections are configured per major.
- Each section must have key and title.

---

## 2) Admin Validation and Persistence for reportSections
File: routes/admin.py

### 2.1 Serialize sections back to frontend
```python
def _serialize_major(doc):
    return {
        ...
        'reportSections': [
            {
                'key': s.key,
                'title': s.title,
                'description': s.description,
            } for s in (doc.reportSections or [])
        ],
        ...
    }
```

### 2.2 Validate incoming reportSections payload
```python
def _normalize_major_payload(data):
    ...
    if 'reportSections' in data:
        raw_sections = data.get('reportSections')
        if raw_sections is None:
            normalized['reportSections'] = []
        elif not isinstance(raw_sections, list):
            raise ValueError('reportSections must be an array')
        else:
            sections = []
            for idx, raw in enumerate(raw_sections):
                if not isinstance(raw, dict):
                    raise ValueError(f'reportSections[{idx}] must be an object')

                key = str(raw.get('key') or '').strip()
                title = str(raw.get('title') or '').strip()
                description = str(raw.get('description') or '')

                if not key or not title:
                    raise ValueError(f'reportSections[{idx}] requires key and title')

                sections.append(ReportSection(key=key, title=title, description=description))
            normalized['reportSections'] = sections
```

### 2.3 Save sections on create/update
```python
@admin_bp.route('/majors', methods=['POST'])
def create_major(current_user):
    ...
    if 'reportSections' in payload:
        doc.reportSections = payload['reportSections']

@admin_bp.route('/majors/<major_id>', methods=['PUT'])
def update_major(current_user, major_id):
    ...
    for field in [..., 'reportSections', ...]:
        if field in payload:
            setattr(doc, field, payload[field])
```

Meaning:
- If admin did not configure sections for a major, major.reportSections can be empty list.
- Invalid section objects are rejected at admin API boundary.

---

## 3) Admin UI Input That Sends reportSections
File: templates/admin/manage_majors.html

### 3.1 Parse report sections JSON from textarea
```javascript
function buildPayload() {
  let sections = [];
  const raw = document.getElementById('reportSections').value.trim();
  if (raw) {
    try { sections = JSON.parse(raw); } catch (e) { throw new Error('Invalid JSON in report sections'); }
    if (!Array.isArray(sections)) throw new Error('Report sections must be an array');
  }

  return {
    ...
    reportSections: sections,
    reportPolicy: {...}
  };
}
```

Meaning:
- UI can submit empty sections if textarea is empty.
- Valid JSON array is required if text is entered.

---

## 4) n8n Webhook Payload Path A (Includes sections)
File: routes/reports.py
Route: POST /api/reports/

```python
payload = {
    ...
    'reportConfig': {
        'language': major_doc.reportLanguage,
        'contentType': major_doc.reportContentType,
        'policy': major_doc.reportPolicy.to_mongo().to_dict() if major_doc.reportPolicy else {},
        'aiContext': major_doc.aiPromptContext,
        'sections': [
            {'key': s.key, 'title': s.title, 'description': s.description}
            for s in (major_doc.reportSections or [])
        ],
    },
}
```

Meaning:
- This route always includes reportConfig.sections (may be empty list).

---

## 5) n8n Webhook Payload Path B (Does NOT include sections)
File: routes/student.py
Route: POST /api/student/reports

```python
payload = {
    ...
    "reportConfig": {
        "language": major_doc.reportLanguage,
        "contentType": major_doc.reportContentType,
        "policy": major_doc.reportPolicy.to_mongo().to_dict() if major_doc.reportPolicy else {}
    }
}
```

Important:
- In this route, reportConfig.sections is not sent.
- If your n8n Code node expects config.sections (or reportConfig.sections mapped to config.sections), this path can produce:
  - No valid sections found in config.sections

---

## 6) Internal Section Consumer (PDF Rendering Order)
File: routes/reports.py
Function: _build_pdf_sections

```python
def _build_pdf_sections(report, content, request_obj=None):
    titles = report.generatedTitles or {}
    major_sections = [s for s in (report.major.reportSections or []) if s and s.key] if report.major else []

    sections = []
    used_keys = set()

    # configured section order first
    for section in major_sections:
        key = str(section.key)
        text = _normalize_section_text((content or {}).get(key, ''))
        if not text:
            continue
        sections.append({
            'key': key,
            'title': titles.get(key) or section.title or _humanize_key(key),
            'content': text,
        })
        used_keys.add(key)

    # append generated sections not in config
    for key, value in (content or {}).items():
        key = str(key)
        if key in used_keys or key.startswith('__'):
            continue
        text = _normalize_section_text(value)
        if not text:
            continue
        sections.append({
            'key': key,
            'title': titles.get(key) or _humanize_key(key),
            'content': text,
        })

    ...
    return sections
```

Meaning:
- Application rendering prefers major.reportSections order.
- Falls back to generated keys when configured sections are missing.

---

## 7) Direct Project-Level Diagnosis for This n8n Error
Given this project code, the error can be triggered by either or both:
1. major.reportSections is empty for selected major.
2. Report created through POST /api/student/reports, whose webhook payload omits reportConfig.sections.

---

## 8) Quick Payload Shape Expected by Your n8n Split Node
If n8n node expects config.sections, ensure the incoming item contains a valid array such as:

```json
{
  "config": {
    "sections": [
      {"key": "introduction", "title": "Introduction", "description": "..."}
    ]
  }
}
```

In this project, the source equivalent currently lives as:
- payload.reportConfig.sections (only in routes/reports.py path)

So if your n8n code reads config.sections directly, add mapping in n8n or ensure sender includes the exact key path.

---

## 9) Files Included in This Trace
- models/major.py
- routes/admin.py
- templates/admin/manage_majors.html
- routes/reports.py
- routes/student.py
