# IMAGE CODEPACK (Flask App)
Date: 2026-03-23

This file collects image-related code from across the project, including:
- Report section image upload/update/delete and rendering
- Cover logo handling in report editor and PDF
- Major image policy toggle
- College/Industry logo upload and persistence paths

---

## 1) Model: Report section images storage
File: flask_app/models/report.py

```python
from mongoengine import Document, StringField, BooleanField, DateTimeField, ReferenceField, DictField, IntField
import datetime

class Report(Document):
    meta = {'collection': 'reports', 'strict': False}
    
    user = ReferenceField('User', required=True)
    
    # Academic
    degree = ReferenceField('Degree', required=True)
    major = ReferenceField('Major', required=True)
    college = ReferenceField('College')
    university = ReferenceField('University')
    
    # Industry
    industry = ReferenceField('Industry')
    
    # Report Cover Page (Page 1)
    projectTitle = StringField(required=True)
    internshipTitle = StringField(default='')
    academicYear = StringField(default='')
    rollNumber = StringField(default='')
    studentEmail = StringField(default='')
    
    # Internship details
    supervisorName = StringField(default='')
    supervisorContact = StringField(default='')
    duration = StringField(default='')
    startDate = StringField(default='')
    endDate = StringField(default='')
    positionTitle = StringField(default='')
    
    # User input for AI
    briefDescription = StringField(required=True)
    keySkills = StringField(default='')
    
    # Generated
    reportLanguage = StringField(default='English')
    generatedContent = DictField(default=dict)
    generatedTitles = DictField(default=dict)
    generatedUiLabels = DictField(default=dict)
    editedContent = DictField(default=dict)
    # { "sectionKey": [ { "url": "...", "filename": "...", "position": "top|middle|bottom", "caption": "", "widthPercent": 100 } ] }
    sectionImages = DictField(default=dict)
    
    status = StringField(
        choices=('pending', 'generating', 'generated', 'edited', 'final', 'error'),
        default='pending'
    )
    errorMessage = StringField(default='')
    
    # Payment
    isPaid = BooleanField(default=False)
    payment = ReferenceField('Payment')
    downloadCount = IntField(default=0)
    
    createdAt = DateTimeField(default=datetime.datetime.utcnow)
    updatedAt = DateTimeField(default=datetime.datetime.utcnow)
```

---

## 2) Model: Major image policy toggle
File: flask_app/models/major.py

```python
from mongoengine import Document, StringField, BooleanField, DateTimeField, ReferenceField, ListField, DictField, EmbeddedDocument, EmbeddedDocumentField, EmbeddedDocumentListField
import datetime

class EmploymentOpportunity(EmbeddedDocument):
    meta = {'strict': False}

    companyType = StringField()
    positions = StringField()

class ReportSection(EmbeddedDocument):
    meta = {'strict': False}

    key = StringField(required=True)
    title = StringField(required=True)
    description = StringField(default='')

class ReportPolicy(EmbeddedDocument):
    meta = {'strict': False}

    strictLanguageOnly = BooleanField(default=False)
    allowedLanguages = ListField(StringField(), default=list)
    allowedScriptsRegex = StringField(default='')
    generationInstruction = StringField(default='')
    fallbackMessage = StringField(default='')
    uiLabels = DictField(default=dict)
    sectionTitleMap = DictField(default=dict)
    contentFeatures = ListField(StringField(), default=list)
    imagesRequired = BooleanField(default=False)

class Major(Document):
    meta = {
        'collection': 'majors',
        'strict': False,
        'indexes': [
            {'fields': ['degree', 'name'], 'unique': True}
        ]
    }
    
    degree = ReferenceField('Degree', required=True)
    name = StringField(required=True)
    
    reportLanguage = StringField(default='English')
    reportContentType = StringField(default='Text')
    aiPromptContext = StringField(default='')
    
    reportPolicy = EmbeddedDocumentField(ReportPolicy, default=ReportPolicy)
    employmentOpportunities = EmbeddedDocumentListField(EmploymentOpportunity, default=list)
    reportSections = EmbeddedDocumentListField(ReportSection, default=list)
    
    isActive = BooleanField(default=True)
    createdAt = DateTimeField(default=datetime.datetime.utcnow)
    updatedAt = DateTimeField(default=datetime.datetime.utcnow)
```

---

## 3) Core backend: report image APIs, preview/PDF image rendering helpers
File: flask_app/routes/reports.py

```python
import os
import io
import uuid
import re
import json
import html
import requests
from werkzeug.utils import secure_filename
from flask import Blueprint, request, jsonify, render_template, send_file, send_from_directory
from routes.auth import token_required
from models.report import Report
from models.major import Major
from models.user import User
from models.industry import Industry
from models.college import College
from models.university import University
from utils.pdf import generate_pdf_from_html

reports_bp = Blueprint('reports', __name__)
REPORT_IMAGE_UPLOAD_FOLDER = os.path.join('static', 'uploads', 'report_images')


def _humanize_key(key=''):
    return str(key).replace('_', ' ').replace('-', ' ').title()


def _to_object_if_json(value):
    if isinstance(value, str):
        raw = value.strip()
        if raw and (raw.startswith('{') or raw.startswith('[')):
            try:
                return json.loads(raw)
            except Exception:
                return value
    return value


def _normalize_section_text(value):
    """Convert light HTML fragments from generators into clean printable text."""
    text = '' if value is None else str(value)
    text = text.replace('\\n', '\n')
    text = re.sub(r'&lt;br\s*/?&gt;', '\n', text)
    text = re.sub(r'&lt;/?p\s*&gt;', '\n\n', text)
    text = text.replace('\r\n', '\n').replace('\r', '\n')

    for _ in range(2):
        decoded = html.unescape(text)
        if decoded == text:
            break
        text = decoded

    text = re.sub(r'(?i)<\s*br\s*/?\s*>', '\n', text)
    text = re.sub(r'(?i)<\s*/\s*p\s*>', '\n\n', text)
    text = re.sub(r'(?i)<\s*p\b[^>]*>', '', text)
    text = re.sub(r'(?i)<\s*/?\s*div\b[^>]*>', '\n', text)
    text = re.sub(r'(?i)<\s*/?\s*li\b[^>]*>', '\n', text)
    text = re.sub(r'<[^>]+>', '', text)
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


def _normalize_asset_url(url, request):
    if not url or not isinstance(url, str):
        return ''
    if url.startswith('data:image/'):
        return url
    if url.startswith('http://') or url.startswith('https://'):
        return url

    base_backend_url = os.getenv('BACKEND_URL', request.host_url.rstrip('/')).rstrip('/')
    if url.startswith('/'):
        return f"{base_backend_url}{url}"
    return f"{base_backend_url}/{url.lstrip('/')}"


def _resolve_cover_logos(content, report, request):
    raw_cover = content.get('__cover', {}) if isinstance(content, dict) else {}
    logo_count = 2
    custom_logos = []

    if isinstance(raw_cover, dict):
        parsed_count = raw_cover.get('logoCount')
        try:
            logo_count = max(0, min(4, int(parsed_count))) if parsed_count is not None else 2
        except (TypeError, ValueError):
            logo_count = 2

        raw_custom = raw_cover.get('logos', [])
        if isinstance(raw_custom, list):
            custom_logos = [
                _normalize_asset_url(v, request)
                for v in raw_custom
                if isinstance(v, str) and v.strip()
            ]

    fallback_logos = [
        _normalize_asset_url(getattr(report.college, 'logo', ''), request) if report.college else '',
        _normalize_asset_url(getattr(report.industry, 'logo', ''), request) if report.industry else '',
    ]
    fallback_logos = [x for x in fallback_logos if x]

    logos = (custom_logos if custom_logos else fallback_logos)[:logo_count]
    return logos


def _resolve_layout_settings(content, report):
    raw_layout = content.get('__layout', {}) if isinstance(content, dict) else {}

    base = {
        'showHeader': True,
        'showFooter': True,
        'headerLeft': report.user.name if report and report.user else 'Internship Report',
        'headerRight': report.projectTitle if report and report.projectTitle else (report.major.name if report and report.major else 'Project Report'),
        'footerText': 'Prepared as part of internship academic submission',
    }

    if not isinstance(raw_layout, dict):
        return base

    return {
        'showHeader': raw_layout.get('showHeader', True) is not False,
        'showFooter': raw_layout.get('showFooter', True) is not False,
        'headerLeft': str(raw_layout.get('headerLeft') or base['headerLeft']),
        'headerRight': str(raw_layout.get('headerRight') or base['headerRight']),
        'footerText': str(raw_layout.get('footerText') or base['footerText']),
    }


def _is_images_enabled(report):
    if not report or not getattr(report, 'major', None):
        return False

    major = report.major
    policy = getattr(major, 'reportPolicy', None)

    if policy:
        if bool(getattr(policy, 'imagesRequired', False)):
            return True
        features = getattr(policy, 'contentFeatures', []) or []
        if any(str(v).lower() == 'images' for v in features):
            return True

    if bool(getattr(major, 'imagesRequired', False)):
        return True

    section_images = getattr(report, 'sectionImages', None) or {}
    return any(isinstance(v, list) and len(v) > 0 for v in section_images.values())


def _build_pdf_sections(report, content, request_obj=None):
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

    section_images = getattr(report, 'sectionImages', None) or {}
    for section in sections:
        key = section['key']
        imgs = section_images.get(key, [])
        if not isinstance(imgs, list):
            imgs = []

        normalized_imgs = []
        for img in imgs:
            if not isinstance(img, dict):
                continue
            item = dict(img)
            if request_obj is not None:
                item['url'] = _normalize_asset_url(item.get('url', ''), request_obj)
            normalized_imgs.append(item)

        section['images_top'] = [i for i in normalized_imgs if i.get('position') == 'top']
        section['images_middle'] = [i for i in normalized_imgs if i.get('position') == 'middle']
        section['images_bottom'] = [i for i in normalized_imgs if i.get('position') == 'bottom']

    return sections


@reports_bp.route('/<report_id>', methods=['GET'])
@token_required
def get_one_report(current_user, report_id):
    r = Report.objects(id=report_id).first()
    if not r:
        return jsonify({'message': 'Not found'}), 404

    if str(r.user.id) != str(current_user.id) and current_user.role != 'admin':
        return jsonify({'message': 'Forbidden'}), 403

    return jsonify({
        '_id': str(r.id),
        'projectTitle': r.projectTitle,
        'status': r.status,
        'generatedContent': _sanitize_content_map(r.generatedContent or {}),
        'editedContent': _sanitize_content_map(r.editedContent or {}),
        'generatedTitles': _sanitize_titles_map(r.generatedTitles or {}),
        'sectionImages': r.sectionImages or {},
        'imagesEnabled': _is_images_enabled(r),
        'college': {
            '_id': str(r.college.id),
            'name': r.college.name,
            'logo': r.college.logo,
        } if r.college else None,
        'industry': {
            '_id': str(r.industry.id),
            'name': r.industry.name,
            'logo': r.industry.logo,
        } if r.industry else None,
    })


@reports_bp.route('/<report_id>/pdf', methods=['GET'])
@token_required
def download_pdf(current_user, report_id):
    r = Report.objects(id=report_id).first()
    if not r:
        return jsonify({'message': 'Not found'}), 404

    content = r.editedContent or r.generatedContent or {}
    sections = _build_pdf_sections(r, content, request)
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
        as_attachment=True,
        download_name=f"{(r.projectTitle or 'Internship_Report').strip()}.pdf",
    )


@reports_bp.route('/<report_id>/pdf-preview', methods=['POST'])
@token_required
def pdf_preview(current_user, report_id):
    r = Report.objects(id=report_id).first()
    if not r:
        return jsonify({'message': 'Not found'}), 404

    data = request.get_json() or {}
    incoming_edited = data.get('editedContent') if isinstance(data.get('editedContent'), dict) else None
    content = incoming_edited or r.editedContent or r.generatedContent or {}
    sections = _build_pdf_sections(r, content, request)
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


@reports_bp.route('/<report_id>/images/<section_key>', methods=['POST'])
@token_required
def upload_section_image(current_user, report_id, section_key):
    r = Report.objects(id=report_id).first()
    if not r:
        return jsonify({'message': 'Not found'}), 404
    if str(r.user.id) != str(current_user.id) and current_user.role != 'admin':
        return jsonify({'message': 'Forbidden'}), 403

    file = request.files.get('image')
    if not file or not file.filename:
        return jsonify({'message': 'No file provided'}), 400

    ext = os.path.splitext(secure_filename(file.filename))[1].lower()
    if ext not in ['.jpg', '.jpeg', '.png', '.gif', '.webp']:
        return jsonify({'message': 'Invalid file type. Allowed: jpg, jpeg, png, gif, webp'}), 400

    folder = os.path.join(REPORT_IMAGE_UPLOAD_FOLDER, str(report_id), section_key)
    os.makedirs(folder, exist_ok=True)

    filename = f"{uuid.uuid4()}{ext}"
    filepath = os.path.join(folder, filename)
    file.save(filepath)

    url = f"/static/uploads/report_images/{report_id}/{section_key}/{filename}"
    image_entry = {
        'url': url,
        'filename': filename,
        'position': 'bottom',
        'caption': '',
        'widthPercent': 100
    }

    images = dict(r.sectionImages or {})
    section_list = list(images.get(section_key, []))
    section_list.append(image_entry)
    images[section_key] = section_list
    r.sectionImages = images
    r.save()

    return jsonify({'image': image_entry}), 201


@reports_bp.route('/<report_id>/images/<section_key>/<filename>', methods=['PUT'])
@token_required
def update_section_image(current_user, report_id, section_key, filename):
    r = Report.objects(id=report_id).first()
    if not r:
        return jsonify({'message': 'Not found'}), 404
    if str(r.user.id) != str(current_user.id) and current_user.role != 'admin':
        return jsonify({'message': 'Forbidden'}), 403

    data = request.get_json() or {}
    images = dict(r.sectionImages or {})
    section_list = list(images.get(section_key, []))

    updated = False
    for img in section_list:
        if isinstance(img, dict) and img.get('filename') == filename:
            if 'position' in data:
                img['position'] = str(data['position'])
            if 'caption' in data:
                img['caption'] = str(data['caption'])
            if 'widthPercent' in data:
                try:
                    img['widthPercent'] = max(10, min(100, int(data['widthPercent'])))
                except (ValueError, TypeError):
                    pass
            updated = True
            break

    if not updated:
        return jsonify({'message': 'Image not found'}), 404

    images[section_key] = section_list
    r.sectionImages = images
    r.save()
    return jsonify({'message': 'Updated'})


@reports_bp.route('/<report_id>/images/<section_key>/<filename>', methods=['DELETE'])
@token_required
def delete_section_image(current_user, report_id, section_key, filename):
    r = Report.objects(id=report_id).first()
    if not r:
        return jsonify({'message': 'Not found'}), 404
    if str(r.user.id) != str(current_user.id) and current_user.role != 'admin':
        return jsonify({'message': 'Forbidden'}), 403

    images = dict(r.sectionImages or {})
    before = list(images.get(section_key, []))
    after = [i for i in before if not (isinstance(i, dict) and i.get('filename') == filename)]

    if len(before) == len(after):
        return jsonify({'message': 'Image not found'}), 404

    images[section_key] = after
    r.sectionImages = images
    r.save()

    filepath = os.path.join(REPORT_IMAGE_UPLOAD_FOLDER, str(report_id), section_key, filename)
    try:
        if os.path.exists(filepath):
            os.remove(filepath)
    except OSError:
        pass

    return jsonify({'message': 'Deleted'})
```

---

## 4) Frontend: report editor image manager + cover logo UI
File: flask_app/templates/student/report_view.html

```html
{% extends "base.html" %}

{% block title %}Report Editor - Anti-Report{% endblock %}

{% block content %}
<ul class="nav nav-tabs mb-4" id="reportTabs" role="tablist">
    <li class="nav-item" id="imageTabNavItem" style="display:none;" role="presentation">
        <a class="nav-link" id="images-tab-btn" data-bs-toggle="tab" href="#imagesPanel">📷 Images</a>
    </li>
</ul>

<div class="tab-pane fade" id="imagesPanel">
    <div id="imageManagerContainer" class="p-3">
        <p class="text-muted">Loading image manager...</p>
    </div>
</div>
{% endblock %}

{% block extra_js %}
<script>
    let logoFileNames = {};
    let sectionImages = {};
    let imagesEnabled = false;

    const getCoverSettings = (content = {}) => {
        const raw = content.__cover;
        if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
            return { logoCount: 2, logos: [] };
        }
        const parsedCount = Number(raw.logoCount);
        const logoCount = Number.isFinite(parsedCount) ? Math.max(0, Math.min(4, parsedCount)) : 2;
        const logos = Array.isArray(raw.logos)
            ? raw.logos.filter(v => typeof v === 'string' && v.trim())
            : [];
        return { logoCount, logos };
    };

    const writeCoverSettings = (next) => {
        editableContent = {
            ...editableContent,
            __cover: {
                logoCount: Math.max(0, Math.min(4, Number(next.logoCount) || 0)),
                logos: Array.isArray(next.logos) ? next.logos : [],
            }
        };
    };

    function initImageManager(reportData, sectionsArray) {
        imagesEnabled = reportData.imagesEnabled === true;
        sectionImages = reportData.sectionImages || {};

        const navItem = document.getElementById('imageTabNavItem');
        if (navItem) {
            navItem.style.display = imagesEnabled ? '' : 'none';
        }

        renderImageManager(sectionsArray);
    }

    function renderImageManager(sectionsArray) {
        const container = document.getElementById('imageManagerContainer');
        if (!container) return;

        if (!imagesEnabled) {
            container.innerHTML = '<p class="text-muted">Images are not enabled for this report type.</p>';
            return;
        }

        container.innerHTML = sectionsArray.map(([key, title]) => `
            <div class="card mb-3">
                <div class="card-header fw-bold">${title}</div>
                <div class="card-body">
                    <div id="imgList_${key}" class="d-flex flex-wrap gap-2 mb-2">
                        ${renderImageThumbnails(key, sectionImages[key] || [])}
                    </div>
                    <label class="btn btn-outline-primary btn-sm">
                        + Upload Image
                        <input type="file" accept="image/jpeg,image/png,image/gif,image/webp"
                               style="display:none" onchange="uploadSectionImage('${key}', this)">
                    </label>
                </div>
            </div>
        `).join('');
    }

    function renderImageThumbnails(sectionKey, images) {
        if (!images || !images.length) return '<p class="text-muted small">No images uploaded yet.</p>';
        return images.map(img => `
            <div class="border rounded p-2" style="width:210px;">
                <img src="${img.url}" style="width:100%;height:120px;object-fit:cover;border-radius:4px;"
                     onerror="this.src='/static/img/placeholder.png'">
                <select class="form-select form-select-sm mt-1"
                        onchange="updateSectionImage('${sectionKey}','${img.filename}','position',this.value)">
                    <option value="top" ${img.position==='top' ?'selected':''}>Top of section</option>
                    <option value="middle" ${img.position==='middle'?'selected':''}>Middle of section</option>
                    <option value="bottom" ${img.position==='bottom'?'selected':''}>Bottom of section</option>
                </select>
                <input type="text" class="form-control form-control-sm mt-1"
                       placeholder="Caption (optional)" value="${img.caption||''}"
                       onchange="updateSectionImage('${sectionKey}','${img.filename}','caption',this.value)">
                <div class="d-flex align-items-center gap-1 mt-1">
                    <small>Width:</small>
                    <input type="range" class="form-range" min="30" max="100"
                           value="${img.widthPercent||100}"
                           oninput="this.nextElementSibling.textContent=this.value+'%'"
                           onchange="updateSectionImage('${sectionKey}','${img.filename}','widthPercent',this.value)">
                    <small>${img.widthPercent||100}%</small>
                </div>
                <button class="btn btn-outline-danger btn-sm w-100 mt-1"
                        onclick="deleteSectionImage('${sectionKey}','${img.filename}')">🗑 Remove</button>
            </div>
        `).join('');
    }

    async function uploadSectionImage(sectionKey, input) {
        const file = input.files[0];
        if (!file) return;

        const allowedTypes = ['image/jpeg','image/png','image/gif','image/webp'];
        if (!allowedTypes.includes(file.type)) {
            alert('Invalid file type. Use JPG, PNG, GIF, or WEBP.');
            input.value = '';
            return;
        }

        const formData = new FormData();
        formData.append('image', file);

        try {
            const res = await fetch(`/api/reports/${reportId}/images/${sectionKey}`, {
                method: 'POST',
                headers: { 'Authorization': `Bearer ${token}` },
                body: formData
            });
            const data = await res.json();
            if (!res.ok) { alert(data.message || 'Upload failed'); return; }

            if (!sectionImages[sectionKey]) sectionImages[sectionKey] = [];
            sectionImages[sectionKey].push(data.image);
            document.getElementById(`imgList_${sectionKey}`).innerHTML =
                renderImageThumbnails(sectionKey, sectionImages[sectionKey]);
            refreshPdfPreview();
        } catch (err) {
            alert('Network error during upload.');
        } finally {
            input.value = '';
        }
    }

    async function updateSectionImage(sectionKey, filename, field, value) {
        const imgs = sectionImages[sectionKey] || [];
        const img = imgs.find(i => i.filename === filename);
        if (img) img[field] = field === 'widthPercent' ? parseInt(value) : value;

        try {
            const res = await fetch(`/api/reports/${reportId}/images/${sectionKey}/${filename}`, {
                method: 'PUT',
                headers: { ...headers },
                body: JSON.stringify({ [field]: value })
            });
            if (res.ok) refreshPdfPreview();
        } catch (err) {
            console.error('Failed to update image metadata:', err);
        }
    }

    async function deleteSectionImage(sectionKey, filename) {
        if (!confirm('Remove this image from the report?')) return;
        try {
            const res = await fetch(`/api/reports/${reportId}/images/${sectionKey}/${filename}`, {
                method: 'DELETE',
                headers
            });
            if (!res.ok) { alert('Failed to delete image.'); return; }
            sectionImages[sectionKey] = (sectionImages[sectionKey] || []).filter(i => i.filename !== filename);
            document.getElementById(`imgList_${sectionKey}`).innerHTML =
                renderImageThumbnails(sectionKey, sectionImages[sectionKey]);
            refreshPdfPreview();
        } catch (err) {
            alert('Network error during delete.');
        }
    }
</script>
{% endblock %}
```

---

## 5) PDF template: cover logos + section images (top/middle/bottom)
File: flask_app/templates/pdf_template.html

```html
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>{{ report.projectTitle }}</title>
</head>
<body>
    <div class="cover-page">
        {% if cover_logos and cover_logos|length > 0 %}
        <div class="logo-row">
            {% for logo in cover_logos %}
            <img class="logo" src="{{ logo }}" alt="logo">
            {% endfor %}
        </div>
        {% endif %}
    </div>

    {% for section in sections %}
    <div class="report-page section-page">
        <div class="section-title">{{ section.title }}</div>

        {% if section.images_top is defined and section.images_top %}
            {% for img in section.images_top %}
            <div style="text-align:center; margin-bottom:10pt; page-break-inside:avoid;">
                <img src="{{ img.url }}"
                        style="width:{{ img.widthPercent|default(100) }}%; max-width:100%; height:auto;"
                        alt="{{ img.caption|default('') }}">
                {% if img.caption %}
                <p style="font-size:9pt;color:#555;margin-top:3pt;text-align:center;">{{ img.caption }}</p>
                {% endif %}
            </div>
            {% endfor %}
        {% endif %}

        <div class="section-content">
            {% if section.images_middle is defined and section.images_middle %}
                {% set paragraphs = section.content.split('\n\n') %}
                {% set mid = (paragraphs|length // 2) %}
                {% for p in paragraphs[:mid] %}
                    {% if p.strip() %}
                    <p>{{ p.strip()|replace('\n','<br>')|safe }}</p>
                    {% endif %}
                {% endfor %}

                {% for img in section.images_middle %}
                <div style="text-align:center;margin:10pt 0;page-break-inside:avoid;">
                    <img src="{{ img.url }}"
                            style="width:{{ img.widthPercent|default(100) }}%;max-width:100%;height:auto;"
                            alt="{{ img.caption|default('') }}">
                    {% if img.caption %}
                    <p style="font-size:9pt;color:#555;margin-top:3pt;text-align:center;">{{ img.caption }}</p>
                    {% endif %}
                </div>
                {% endfor %}

                {% for p in paragraphs[mid:] %}
                    {% if p.strip() %}
                    <p>{{ p.strip()|replace('\n','<br>')|safe }}</p>
                    {% endif %}
                {% endfor %}
            {% endif %}
        </div>

        {% if section.images_bottom is defined and section.images_bottom %}
            {% for img in section.images_bottom %}
            <div style="text-align:center;margin-top:10pt;page-break-inside:avoid;">
                <img src="{{ img.url }}"
                        style="width:{{ img.widthPercent|default(100) }}%;max-width:100%;height:auto;"
                        alt="{{ img.caption|default('') }}">
                {% if img.caption %}
                <p style="font-size:9pt;color:#555;margin-top:3pt;text-align:center;">{{ img.caption }}</p>
                {% endif %}
            </div>
            {% endfor %}
        {% endif %}
    </div>
    {% endfor %}
</body>
</html>
```

---

## 6) Student profile logo upload API usage (college/industry logos)
File: flask_app/templates/student/profile.html

```javascript
async function uploadLogo(type, fileInputId, hintId) {
    const fileInput = document.getElementById(fileInputId);
    const file = fileInput.files && fileInput.files[0];
    if (!file) {
        showAlert('warning', 'Please select an image first');
        return '';
    }

    const fd = new FormData();
    fd.append('logo', file);
    const res = await fetch(`/api/upload/logo/${type}`, {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${token}` },
        body: fd
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.message || 'Logo upload failed');

    const hint = document.getElementById(hintId);
    hint.textContent = `Logo uploaded: ${data.path}`;
    return data.path;
}

document.getElementById('uploadCollegeLogoBtn').addEventListener('click', async () => {
    newCollegeLogoPath = await uploadLogo('college', 'newCollegeLogoFile', 'newCollegeLogoHint');
});

document.getElementById('uploadIndustryLogoBtn').addEventListener('click', async () => {
    newIndustryLogoPath = await uploadLogo('industry', 'newIndustryLogoFile', 'newIndustryLogoHint');
});
```

---

## 7) Backend logo upload endpoint
File: flask_app/routes/upload.py

```python
import os
import io
import uuid
from PIL import Image
from flask import Blueprint, request, jsonify
from routes.auth import token_required

upload_bp = Blueprint('upload', __name__)

BASE_UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'uploads')


@upload_bp.route('/logo/<upload_type>', methods=['POST'])
@token_required
def upload_logo(current_user, upload_type):
    if upload_type not in ['college', 'industry']:
        return jsonify({'message': 'Invalid type'}), 400

    file = request.files.get('logo')
    if not file:
        return jsonify({'message': 'No file uploaded'}), 400

    if not file.mimetype or not file.mimetype.startswith('image/'):
        return jsonify({'message': 'Only images allowed'}), 400

    folder = 'colleges' if upload_type == 'college' else 'industries'
    target_dir = os.path.join(BASE_UPLOAD_DIR, folder)
    os.makedirs(target_dir, exist_ok=True)

    filename = f"{uuid.uuid4().hex}.png"
    filepath = os.path.join(target_dir, filename)

    try:
        image = Image.open(io.BytesIO(file.read())).convert('RGBA')

        image.thumbnail((300, 300))
        canvas = Image.new('RGBA', (300, 300), (255, 255, 255, 255))
        x = (300 - image.width) // 2
        y = (300 - image.height) // 2
        canvas.paste(image, (x, y), image)
        canvas.convert('RGB').save(filepath, format='PNG')

        rel_path = f"/uploads/{folder}/{filename}"
        return jsonify({'path': rel_path, 'filename': filename})
    except Exception as exc:
        return jsonify({'message': str(exc)}), 500
```

---

## 8) Student API response fields related to images
File: flask_app/routes/student.py

```python
def _is_images_enabled(report):
    if not report or not getattr(report, 'major', None):
        return False

    major = report.major
    policy = getattr(major, 'reportPolicy', None)

    if policy:
        if bool(getattr(policy, 'imagesRequired', False)):
            return True
        features = getattr(policy, 'contentFeatures', []) or []
        if any(str(v).lower() == 'images' for v in features):
            return True

    if bool(getattr(major, 'imagesRequired', False)):
        return True

    section_images = getattr(report, 'sectionImages', None) or {}
    return any(isinstance(v, list) and len(v) > 0 for v in section_images.values())


@student_bp.route('/reports/<report_id>', methods=['GET'])
@token_required
def get_report(current_user, report_id):
    r = Report.objects(id=report_id, user=current_user.id).first()
    if not r:
        return jsonify({'message': 'Not found'}), 404

    return jsonify({
        '_id': str(r.id),
        'projectTitle': r.projectTitle,
        'status': r.status,
        'generatedContent': _sanitize_content_map(r.generatedContent or {}),
        'editedContent': _sanitize_content_map(r.editedContent or {}),
        'generatedTitles': _sanitize_titles_map(r.generatedTitles or {}),
        'sectionImages': r.sectionImages or {},
        'imagesEnabled': _is_images_enabled(r),
        'createdAt': r.createdAt.isoformat()
    })
```

---

## 9) Admin major image policy UI
File: flask_app/templates/admin/manage_majors.html

```html
<div class="col-12">
  <div class="border rounded p-3 bg-light-subtle">
    <h6 class="mb-2">Image Policy</h6>
    <div class="row g-2 align-items-end">
      <div class="col-md-3">
        <div class="form-check">
          <input class="form-check-input" type="checkbox" id="imagesRequired">
          <label class="form-check-label" for="imagesRequired">Enable Images</label>
        </div>
      </div>
    </div>
  </div>
</div>

reportPolicy: {
  strictLanguageOnly: document.getElementById('strictLanguageOnly').checked,
  allowedLanguages: parseCsv(document.getElementById('allowedLanguages').value),
  allowedScriptsRegex: document.getElementById('allowedScriptsRegex').value,
  generationInstruction: document.getElementById('generationInstruction').value,
  fallbackMessage: document.getElementById('fallbackMessage').value,
  contentFeatures: parseCsv(document.getElementById('contentFeatures').value).map(v => v.toLowerCase()),
  imagesRequired: document.getElementById('imagesRequired').checked
}
```

---

## 10) College/Industry logo fields and admin edit paths
Files: flask_app/models/college.py, flask_app/models/industry.py, flask_app/routes/admin.py, flask_app/templates/admin/manage_colleges.html, flask_app/templates/admin/manage_industries.html

```python
# models/college.py
logo = StringField(default='')

# models/industry.py
logo = StringField(default='')

# routes/admin.py update fields include logo
for field in ['name', 'university', 'villageCityName', 'tehsil', 'district', 'state', 'website', 'logo', 'isVerified', 'isActive']:
    if field in data:
        setattr(doc, field, data[field])

for field in ['name', 'villageCityName', 'tehsil', 'district', 'state', 'website', 'logo', 'isVerified', 'isActive']:
    if field in data:
        setattr(doc, field, data[field])
```

```javascript
// templates/admin/manage_colleges.html
const logo = prompt('College logo path/url', c.logo || '');
await fetch(`/api/admin/colleges/${c._id}`, { method: 'PUT', headers, body: JSON.stringify({ name, logo: logo || '' }) });

// templates/admin/manage_industries.html
const logo = prompt('Industry logo path/url', i.logo || '');
await fetch(`/api/admin/industries/${i._id}`, { method: 'PUT', headers, body: JSON.stringify({ name, logo: logo || '' }) });
```

---

End of image codepack.
