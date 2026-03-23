# HTML Tag Display Issue - Related Code Pack

This file contains all key code paths related to visible HTML tags (e.g., br/p tags) in editor content and PDF output.

## 1) Route Registration (Both Pipelines Active)
Source: flask_app/app.py

```python
from routes.student import student_bp
app.register_blueprint(student_bp, url_prefix='/api/student')

from routes.reports import reports_bp
app.register_blueprint(reports_bp, url_prefix='/api/reports')
```

Why it matters:
- Two pipelines exist: /api/student/... and /api/reports/...
- If different endpoints are hit by UI/n8n, behavior can diverge.

---

## 2) Report Model Storage Fields
Source: flask_app/models/report.py

```python
generatedContent = DictField(default=dict)
generatedTitles = DictField(default=dict)
generatedUiLabels = DictField(default=dict)
editedContent = DictField(default=dict)
```

Why it matters:
- Raw content is persisted in dict fields.
- If not sanitized consistently on every write/read path, tags can survive.

---

## 3) Reports Pipeline - Core Sanitization + PDF Build
Source: flask_app/routes/reports.py

### 3.1 Normalize and sanitize helpers
```python
def _normalize_section_text(value):
    """Convert light HTML fragments from generators into clean printable text."""
    text = '' if value is None else str(value)
    text = text.replace('\r\n', '\n').replace('\r', '\n')

    # Handle escaped/double-escaped payloads from webhook flows.
    for _ in range(2):
        decoded = html.unescape(text)
        if decoded == text:
            break
        text = decoded

    # Common formatting from n8n/LLM HTML output.
    text = re.sub(r'(?i)<\s*br\s*/?\s*>', '\n', text)
    text = re.sub(r'(?i)<\s*/\s*p\s*>', '\n\n', text)
    text = re.sub(r'(?i)<\s*p\b[^>]*>', '', text)
    text = re.sub(r'(?i)<\s*/?\s*div\b[^>]*>', '\n', text)
    text = re.sub(r'(?i)<\s*/?\s*li\b[^>]*>', '\n', text)

    # Strip any other tags so raw HTML never leaks into PDF text.
    text = re.sub(r'<[^>]+>', '', text)

    # Compact excessive blank lines while preserving paragraph breaks.
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def _sanitize_content_map(content):
    if not isinstance(content, dict):
        return {}
    out = {}
    for key, value in content.items():
        skey = str(key)
        if skey.startswith('__'):
            out[skey] = value
        else:
            out[skey] = _normalize_section_text(value)
    return out


def _sanitize_titles_map(titles):
    if not isinstance(titles, dict):
        return {}
    out = {}
    for key, value in titles.items():
        out[str(key)] = _normalize_section_text(value)
    return out
```

### 3.2 Section builder used for PDF
```python
def _build_pdf_sections(report, content):
    titles = report.generatedTitles or {}
    major_sections = [s for s in (report.major.reportSections or []) if s and s.key] if report.major else []

    sections = []
    used_keys = set()

    # Keep configured section order first (same idea as old project behavior).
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

    # Append any extra generated sections not present in configured list.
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

    return sections
```

### 3.3 Report GET payload to editor
```python
@reports_bp.route('/<report_id>', methods=['GET'])
@token_required
def get_one_report(current_user, report_id):
    ...
    return jsonify({
        ...
        'generatedContent': _sanitize_content_map(r.generatedContent or {}),
        'editedContent': _sanitize_content_map(r.editedContent or {}),
        'generatedTitles': _sanitize_titles_map(r.generatedTitles or {}),
        ...
    })
```

### 3.4 PDF preview endpoint
```python
@reports_bp.route('/<report_id>/pdf-preview', methods=['POST'])
@token_required
def pdf_preview(current_user, report_id):
    ...
    data = request.get_json() or {}
    incoming_edited = data.get('editedContent') if isinstance(data.get('editedContent'), dict) else None
    content = incoming_edited or r.editedContent or r.generatedContent or {}
    sections = _build_pdf_sections(r, content)
    ...
    html_string = render_template(
        'pdf_template.html',
        report=r,
        college=college,
        university=university,
        industry=industry,
        cover_logos=cover_logos,
        layout_settings=layout_settings,
        sections=sections,
    )
```

### 3.5 n8n callback endpoint (reports pipeline)
```python
@reports_bp.route('/<report_id>/generated', methods=['PUT'])
def n8n_generated(report_id):
    data = request.get_json() or {}
    raw_generated_content = data.get('generatedContent', {})
    raw_generated_titles = data.get('generatedTitles', {})
    raw_generated_ui_labels = data.get('generatedUiLabels', {})

    has_object_string_payload = any(
        isinstance(v, str) and '[object Object]' in v
        for v in [raw_generated_content, raw_generated_titles, raw_generated_ui_labels]
    )
    if has_object_string_payload:
        return jsonify({
            'message': (
                'Invalid callback payload from n8n: object fields were sent as strings. '
                'In HTTP Request node JSON body, remove quotes around expressions '
                'or send one full expression object.'
            )
        }), 400

    generated_content = _to_object_if_json(raw_generated_content)
    generated_titles = _to_object_if_json(raw_generated_titles)
    generated_ui_labels = _to_object_if_json(raw_generated_ui_labels)

    ...

    for key, value in generated_content.items():
        if isinstance(value, dict):
            normalized_content[key] = _normalize_section_text(value.get('sectionContent', value.get('content', '')))
            title = str(value.get('sectionTitle', value.get('title', ''))).strip()
            if title and key not in normalized_titles:
                normalized_titles[key] = title
        else:
            normalized_content[key] = _normalize_section_text(value)

    ...
    r.generatedContent = _sanitize_content_map(normalized_content)
    r.generatedTitles = _sanitize_titles_map(normalized_titles)
    if isinstance(generated_ui_labels, dict):
        r.generatedUiLabels = generated_ui_labels
    r.editedContent = _sanitize_content_map(normalized_content)
    r.status = 'generated'
    r.save()
```

### 3.6 Report content save endpoint
```python
@reports_bp.route('/<report_id>/content', methods=['PUT'])
@token_required
def update_content(current_user, report_id):
    ...
    r.editedContent = _sanitize_content_map(data['editedContent'])
    r.status = 'edited'
    r.save()
```

---

## 4) Student Pipeline - Parallel Callback/GET/Save/PDF Paths
Source: flask_app/routes/student.py

### 4.1 n8n callback URL in student create flow
```python
"callbackUrl": f"{base_backend_url}/api/student/reports/{r.id}/generated",
```

### 4.2 student callback endpoint
```python
@student_bp.route('/reports/<report_id>/generated', methods=['PUT'])
def n8n_callback(report_id):
    ...
    raw_gen_content = data.get('generatedContent', {})
    raw_gen_titles = data.get('generatedTitles', {})

    has_object_string_payload = any(
        isinstance(v, str) and '[object Object]' in v
        for v in [raw_gen_content, raw_gen_titles]
    )
    if has_object_string_payload:
        return jsonify({
            'message': (
                'Invalid callback payload from n8n: object fields were sent as strings. '
                'In HTTP Request node JSON body, remove quotes around expressions '
                'or send one full expression object.'
            )
        }), 400

    gen_content = _to_object_if_json(raw_gen_content)
    gen_titles = _to_object_if_json(raw_gen_titles)

    normalized_content = {}
    normalized_titles = dict(gen_titles) if isinstance(gen_titles, dict) else {}

    if isinstance(gen_content, dict):
        for k, v in gen_content.items():
            if isinstance(v, dict):
                normalized_content[k] = _normalize_section_text(v.get('sectionContent', v.get('content', '')))
                title = str(v.get('sectionTitle', v.get('title', ''))).strip()
                if title and k not in normalized_titles:
                    normalized_titles[k] = title
            else:
                normalized_content[k] = _normalize_section_text(v)

    r.generatedContent = _sanitize_content_map(normalized_content)
    r.generatedTitles = _sanitize_titles_map(normalized_titles)
    r.editedContent = _sanitize_content_map(normalized_content)
    r.status = 'generated'
    r.save()
```

### 4.3 student GET endpoint
```python
@student_bp.route('/reports/<report_id>', methods=['GET'])
@token_required
def get_report(current_user, report_id):
    ...
    return jsonify({
        '_id': str(r.id),
        'projectTitle': r.projectTitle,
        'status': r.status,
        'generatedContent': _sanitize_content_map(r.generatedContent or {}),
        'editedContent': _sanitize_content_map(r.editedContent or {}),
        'generatedTitles': _sanitize_titles_map(r.generatedTitles or {}),
        'createdAt': r.createdAt.isoformat()
    })
```

### 4.4 student content save endpoint
```python
@student_bp.route('/reports/<report_id>/content', methods=['PUT'])
@token_required
def update_report_content(current_user, report_id):
    ...
    r.editedContent = _sanitize_content_map(data['editedContent'])
    r.status = 'edited'
    r.save()
```

### 4.5 student PDF preview endpoint
```python
@student_bp.route('/reports/<report_id>/pdf-preview', methods=['POST'])
@token_required
def generate_pdf_preview(current_user, report_id):
    data = request.get_json()
    edited_content = data.get('editedContent', {})
    ...
    sections = []
    for k, content in edited_content.items():
        if str(k).startswith('__'):
            continue
        clean_content = _normalize_section_text(content)
        if not clean_content:
            continue
        sections.append({
            'title': titles.get(k, k),
            'content': clean_content
        })

    html_string = render_template(
        'pdf_template.html',
        report=r,
        college=college,
        university=university,
        sections=sections
    )
```

---

## 5) Editor Frontend (Where user sees text)
Source: flask_app/templates/student/report_view.html

### 5.1 API endpoints used by editor
```javascript
const res = await fetch(`/api/reports/${reportId}`, {
...
const res = await fetch(`/api/reports/${reportId}/content`, {
...
const res = await fetch(`/api/reports/${reportId}/pdf-preview`, {
```

### 5.2 editor-side normalize/sanitize
```javascript
const normalizeEditorText = (value) => {
    let text = value == null ? '' : String(value);
    text = text.replace(/\r\n?/g, '\n');

    // Decode escaped HTML once/twice to handle webhook-escaped payloads.
    for (let i = 0; i < 2; i++) {
        const ta = document.createElement('textarea');
        ta.innerHTML = text;
        const decoded = ta.value;
        if (decoded === text) break;
        text = decoded;
    }

    text = text.replace(/<\s*br\s*\/?\s*>/gi, '\n');
    text = text.replace(/<\s*\/\s*p\s*>/gi, '\n\n');
    text = text.replace(/<\s*p\b[^>]*>/gi, '');
    text = text.replace(/<\s*\/?\s*div\b[^>]*>/gi, '\n');
    text = text.replace(/<\s*\/?\s*li\b[^>]*>/gi, '\n');
    text = text.replace(/<[^>]+>/g, '');
    text = text.replace(/\n{3,}/g, '\n\n');
    return text.trim();
};

const sanitizeEditableContent = (content) => {
    const out = {};
    Object.entries(content || {}).forEach(([key, val]) => {
        if (String(key).startsWith('__')) {
            out[key] = val;
        } else {
            out[key] = normalizeEditorText(val);
        }
    });
    return out;
};
```

### 5.3 load + render into textarea
```javascript
editableContent = reportData.editedContent && Object.keys(reportData.editedContent).length > 0
    ? reportData.editedContent
    : reportData.generatedContent || {};
editableContent = sanitizeEditableContent(editableContent);

...

<textarea class="form-control section-editor" data-key="${key}" rows="8">${text}</textarea>
```

### 5.4 save/preview/download send sanitized content
```javascript
body: JSON.stringify({ editedContent: sanitizeEditableContent(editableContent) })
```

---

## 6) PDF Template Final Rendering Layer
Source: flask_app/templates/pdf_template.html

```jinja2
<div class="section-content">{{ section.content
    |replace('<br>', '\n')
    |replace('<br/>', '\n')
    |replace('<br />', '\n')
    |replace('&lt;br&gt;', '\n')
    |replace('&lt;br/&gt;', '\n')
    |replace('&lt;br /&gt;', '\n')
    |replace('</p>', '\n\n')
    |replace('<p>', '')
    |replace('&lt;/p&gt;', '\n\n')
    |replace('&lt;p&gt;', '')
    |e
    |replace('\n', '<br>')
    |safe }}</div>
```

Why it matters:
- This is the last layer before PDF output.
- If upstream content contains unusual encoded variants not matched here, tags can still appear.

---

## 7) Known Architecture Risk
- Both pipelines are active:
  - reports pipeline: /api/reports/... 
  - student pipeline: /api/student/reports/...
- n8n callback may target either path based on create route used.
- Any mismatch between these paths can produce inconsistent sanitization behavior.

---

## 8) Quick Verification Commands

### 8.1 Check callback URLs in code
```powershell
rg "callbackUrl|/generated" flask_app/routes
```

### 8.2 Check where editor is calling APIs
```powershell
rg "fetch\(`/api/reports/\$\{reportId\}" flask_app/templates/student/report_view.html
```

### 8.3 Check key sanitization functions exist
```powershell
rg "def _normalize_section_text|def _sanitize_content_map|def _sanitize_titles_map" flask_app/routes/reports.py flask_app/routes/student.py
```

---

Prepared for senior debugging handoff.
Date: 2026-03-23
