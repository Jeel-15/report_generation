# PDF Blank Pages - Related Code Pack

This file contains only the code paths that directly affect blank pages appearing in PDF output.

## 1) PDF Renderer Settings
Source: flask_app/utils/pdf.py

```python
import os
from playwright.sync_api import sync_playwright

def generate_pdf_from_html(html_content):
    """Generates a PDF bytes object from an HTML string using Playwright."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        page.set_content(html_content, wait_until='networkidle')

        pdf_bytes = page.pdf(
            format="A4",
            print_background=True,
            margin={"top": "20mm", "bottom": "20mm", "left": "20mm", "right": "20mm"}
        )

        browser.close()
        return pdf_bytes
```

Why it matters:
- A4 + fixed margins define available printable height.
- Combined with template heights/page-break CSS, this can cause overflow and blank pages.

---

## 2) Reports Pipeline - PDF Preview/Download Rendering
Source: flask_app/routes/reports.py

### 2.1 download endpoint
```python
@reports_bp.route('/<report_id>/pdf', methods=['GET'])
@token_required
def download_pdf(current_user, report_id):
    r = Report.objects(id=report_id).first()
    if not r:
        return jsonify({'message': 'Not found'}), 404

    if str(r.user.id) != str(current_user.id) and current_user.role != 'admin':
        return jsonify({'message': 'Forbidden'}), 403

    content = r.editedContent or r.generatedContent or {}
    sections = _build_pdf_sections(r, content)
    cover_logos = _resolve_cover_logos(content, r, request)
    layout_settings = _resolve_layout_settings(content, r)

    college = College.objects(id=r.college.id).first() if r.college else None
    university = University.objects(id=r.university.id).first() if r.university else None
    industry = Industry.objects(id=r.industry.id).first() if r.industry else None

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
    pdf_bytes = generate_pdf_from_html(html_string)

    file_name = f"{(r.projectTitle or 'Internship_Report').strip()}.pdf"
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype='application/pdf',
        as_attachment=True,
        download_name=file_name,
    )
```

### 2.2 preview endpoint
```python
@reports_bp.route('/<report_id>/pdf-preview', methods=['POST'])
@token_required
def pdf_preview(current_user, report_id):
    r = Report.objects(id=report_id).first()
    if not r:
        return jsonify({'message': 'Not found'}), 404

    if str(r.user.id) != str(current_user.id) and current_user.role != 'admin':
        return jsonify({'message': 'Forbidden'}), 403

    data = request.get_json() or {}
    incoming_edited = data.get('editedContent') if isinstance(data.get('editedContent'), dict) else None
    content = incoming_edited or r.editedContent or r.generatedContent or {}
    sections = _build_pdf_sections(r, content)
    cover_logos = _resolve_cover_logos(content, r, request)
    layout_settings = _resolve_layout_settings(content, r)

    college = College.objects(id=r.college.id).first() if r.college else None
    university = University.objects(id=r.university.id).first() if r.university else None
    industry = Industry.objects(id=r.industry.id).first() if r.industry else None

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
    pdf_bytes = generate_pdf_from_html(html_string)

    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype='application/pdf',
        as_attachment=False,
        download_name='preview.pdf',
    )
```

### 2.3 section builder feeding template
```python
def _build_pdf_sections(report, content):
    titles = report.generatedTitles or {}
    major_sections = [s for s in (report.major.reportSections or []) if s and s.key] if report.major else []

    sections = []
    used_keys = set()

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

Why it matters:
- Number/order of sections directly affects page break positions.
- Empty/near-empty sections can still produce pages if template forces break per section.

---

## 3) Student Pipeline - Alternate PDF Preview Path
Source: flask_app/routes/student.py

```python
@student_bp.route('/reports/<report_id>/pdf-preview', methods=['POST'])
@token_required
def generate_pdf_preview(current_user, report_id):
    data = request.get_json()
    edited_content = data.get('editedContent', {})

    r = Report.objects(id=report_id, user=current_user.id).first()
    if not r:
        return jsonify({'message': 'Not found'}), 404

    titles = r.generatedTitles or {}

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

    college = College.objects(id=r.college.id).first() if r.college else None
    university = University.objects(id=r.university.id).first() if r.university else None

    html_string = render_template(
        'pdf_template.html',
        report=r,
        college=college,
        university=university,
        sections=sections
    )

    pdf_bytes = generate_pdf_from_html(html_string)
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype='application/pdf',
        as_attachment=False,
        download_name=f"{r.projectTitle}.pdf"
    )
```

Why it matters:
- This is a second PDF path with slightly different template context.
- If this endpoint is hit, pagination can differ from reports pipeline.

---

## 4) Core Template Pagination (Primary Blank-Page Source)
Source: flask_app/templates/pdf_template.html

```html
<style>
    @page {
        size: A4;
        margin: 20mm;
    }

    .report-page {
        page-break-inside: auto;
    }

    .section-page {
        page-break-before: always;
    }

    .cover-page {
        text-align: center;
        display: flex;
        flex-direction: column;
        justify-content: flex-start;
        height: 245mm;
        padding-top: 8mm;
        padding-bottom: 4mm;
        page-break-after: always;
        overflow: hidden;
    }

    .page-header {
        margin-bottom: 8mm;
    }

    .page-footer {
        margin-top: 8mm;
    }
</style>
```

```html
<div class="cover-page"> ... </div>

<div class="report-page toc">
    ...
</div>

{% for section in sections %}
<div class="report-page section-page">
    ...
    <div class="page-content">
        <div class="section-title">{{ section.title }}</div>
        <div class="section-content">{{ section.content
            |replace('\\n', '\n')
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
            |replace('\n', '<br>')
            |safe }}</div>
    </div>
    ...
</div>
{% endfor %}
```

Why it matters:
- `cover-page` fixed height + `@page` margin can push content.
- Per-section `page-break-before: always` guarantees a new page for each section.
- Header/footer margins can isolate footer onto a separate page if remaining space is tight.

---

## 5) Endpoint Path Mismatch Risk (Can Change Which Pagination Code Runs)
Sources:
- flask_app/routes/reports.py
- flask_app/routes/student.py
- flask_app/templates/student/report_view.html

```python
# reports callback path
'callbackUrl': f"{base_backend_url}/api/reports/{report.id}/generated"

# student callback path
"callbackUrl": f"{base_backend_url}/api/student/reports/{r.id}/generated"
```

```javascript
// report editor currently uses reports pipeline endpoints
fetch(`/api/reports/${reportId}`)
fetch(`/api/reports/${reportId}/content`)
fetch(`/api/reports/${reportId}/pdf-preview`)
```

Why it matters:
- If generation uses one pipeline and preview uses another, content/section shape may differ and affect pagination.

---

Prepared for debugging handoff.
Date: 2026-03-23
