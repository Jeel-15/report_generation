# Admin Panel - Manage Major Full Logic Code Pack

This file contains the complete major-management logic used by the admin panel: routing, authorization, model structure, API CRUD endpoints, and frontend page logic.

## 1) App Blueprint Registration
Source: flask_app/app.py

```python
from routes.admin import admin_bp
app.register_blueprint(admin_bp, url_prefix='/api/admin')
```

---

## 2) Page Route for Admin Major Screen
Source: flask_app/routes/pages.py

```python
@pages_bp.route('/admin/majors')
def admin_majors():
    return render_template('admin/manage_majors.html')
```

---

## 3) Authorization Layer Used by Admin Major APIs
Source: flask_app/routes/admin.py

```python
from functools import wraps
from routes.auth import token_required

admin_bp = Blueprint('admin', __name__)


def admin_required(f):
    @wraps(f)
    @token_required
    def decorated(current_user, *args, **kwargs):
        if current_user.role != 'admin':
            return jsonify({'message': 'Admin privilege required'}), 403
        return f(current_user, *args, **kwargs)
    return decorated
```

---

## 4) Major Model (Data Structure)
Source: flask_app/models/major.py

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

## 5) Admin Major Serializer + CRUD APIs
Source: flask_app/routes/admin.py

```python
def _obj_id(doc):
    return str(doc.id) if doc else None


def _serialize_major(doc):
    return {
        '_id': _obj_id(doc),
        'name': doc.name,
        'degree': {
            '_id': _obj_id(doc.degree),
            'name': doc.degree.name,
        } if doc.degree else None,
        'reportLanguage': doc.reportLanguage,
        'reportContentType': doc.reportContentType,
        'aiPromptContext': doc.aiPromptContext,
        'reportPolicy': doc.reportPolicy.to_mongo().to_dict() if doc.reportPolicy else {},
        'reportSections': [
            {
                'key': s.key,
                'title': s.title,
                'description': s.description,
            } for s in (doc.reportSections or [])
        ],
        'isActive': doc.isActive,
        'createdAt': doc.createdAt.isoformat() if doc.createdAt else None,
    }


@admin_bp.route('/majors', methods=['GET'])
@admin_required
def get_majors(current_user):
    q = str(request.args.get('q', '')).strip()
    degree = str(request.args.get('degree', '')).strip()

    filters = {}
    if q:
        filters['name__icontains'] = q
    if degree:
        filters['degree'] = degree

    docs = Major.objects(**filters).order_by('name')
    return jsonify([_serialize_major(m) for m in docs])


@admin_bp.route('/majors/<major_id>', methods=['GET'])
@admin_required
def get_major(current_user, major_id):
    doc = Major.objects(id=major_id).first()
    if not doc:
        return jsonify({'message': 'Not found'}), 404
    return jsonify(_serialize_major(doc))


@admin_bp.route('/majors', methods=['POST'])
@admin_required
def create_major(current_user):
    data = request.get_json() or {}
    if not data.get('name') or not data.get('degree'):
        return jsonify({'message': 'Missing required fields'}), 400

    doc = Major(
        name=data['name'],
        degree=data['degree'],
        reportLanguage=data.get('reportLanguage', 'English'),
        reportContentType=data.get('reportContentType', 'Text'),
        aiPromptContext=data.get('aiPromptContext', ''),
        isActive=data.get('isActive', True),
    )
    if 'reportPolicy' in data:
        doc.reportPolicy = data['reportPolicy']
    if 'reportSections' in data:
        doc.reportSections = data['reportSections']

    doc.save()
    return jsonify(_serialize_major(doc)), 201


@admin_bp.route('/majors/<major_id>', methods=['PUT'])
@admin_required
def update_major(current_user, major_id):
    doc = Major.objects(id=major_id).first()
    if not doc:
        return jsonify({'message': 'Not found'}), 404

    data = request.get_json() or {}
    for field in [
        'name',
        'degree',
        'reportLanguage',
        'reportContentType',
        'aiPromptContext',
        'reportPolicy',
        'reportSections',
        'isActive',
    ]:
        if field in data:
            setattr(doc, field, data[field])
    doc.updatedAt = datetime.utcnow()
    doc.save()
    return jsonify(_serialize_major(doc))


@admin_bp.route('/majors/<major_id>', methods=['DELETE'])
@admin_required
def delete_major(current_user, major_id):
    Major.objects(id=major_id).delete()
    return jsonify({'message': 'Deleted'})
```

---

## 6) Admin Manage Majors Page (UI + API Integration)
Source: flask_app/templates/admin/manage_majors.html

```html
<div class="d-flex justify-content-between align-items-center mb-3">
  <h3>Manage Major Policies</h3>
  <button class="btn btn-primary" onclick="openCreate()">Add Major</button>
</div>

<div class="card shadow-sm mb-3">
  <div class="card-body row g-2 align-items-end">
    <div class="col-md-4">
      <label class="form-label">Filter by Degree</label>
      <select id="filterDegree" class="form-select"></select>
    </div>
    <div class="col-md-2">
      <button class="btn btn-outline-primary w-100" onclick="loadMajors()">Apply</button>
    </div>
  </div>
</div>

<div class="card shadow-sm">
  <div class="card-body table-responsive">
    <table class="table table-striped align-middle">
      <thead>
        <tr>
          <th>Name</th><th>Degree</th><th>Language</th><th>Content Type</th><th>Actions</th>
        </tr>
      </thead>
      <tbody id="rows"><tr><td colspan="5" class="text-center">Loading...</td></tr></tbody>
    </table>
  </div>
</div>
```

```javascript
const token = localStorage.getItem('token');
if (!token) location.href = '/login';
const headers = { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' };
let modal;
let degrees = [];

function parseCsv(value) {
  return String(value || '').split(',').map(v => v.trim()).filter(Boolean);
}

function buildPayload() {
  let sections = [];
  const raw = document.getElementById('reportSections').value.trim();
  if (raw) {
    try { sections = JSON.parse(raw); } catch (e) { throw new Error('Invalid JSON in report sections'); }
    if (!Array.isArray(sections)) throw new Error('Report sections must be an array');
  }

  return {
    name: document.getElementById('name').value.trim(),
    degree: document.getElementById('degree').value,
    reportLanguage: document.getElementById('reportLanguage').value.trim() || 'English',
    reportContentType: document.getElementById('reportContentType').value.trim() || 'Text',
    reportSections: sections,
    reportPolicy: {
      strictLanguageOnly: document.getElementById('strictLanguageOnly').checked,
      allowedLanguages: parseCsv(document.getElementById('allowedLanguages').value),
      allowedScriptsRegex: document.getElementById('allowedScriptsRegex').value,
      generationInstruction: document.getElementById('generationInstruction').value,
      fallbackMessage: document.getElementById('fallbackMessage').value,
      contentFeatures: parseCsv(document.getElementById('contentFeatures').value).map(v => v.toLowerCase())
    }
  };
}

function setDegreeOptions(id, selected = '') {
  const select = document.getElementById(id);
  select.innerHTML = '<option value="">Select Degree</option>' + degrees.map(d => {
    const selectedAttr = String(d._id) === String(selected) ? 'selected' : '';
    return `<option value="${d._id}" ${selectedAttr}>${d.name}</option>`;
  }).join('');
}

async function loadDegrees() {
  const res = await fetch('/api/admin/degrees', { headers });
  degrees = await res.json();
  setDegreeOptions('filterDegree', document.getElementById('filterDegree').value || '');
  setDegreeOptions('degree', document.getElementById('degree').value || '');
}

async function loadMajors() {
  const degree = document.getElementById('filterDegree').value;
  const qs = degree ? `?degree=${encodeURIComponent(degree)}` : '';
  const res = await fetch('/api/admin/majors' + qs, { headers });
  const data = await res.json();
  document.getElementById('rows').innerHTML = (data || []).map(m => `
    <tr>
      <td>${m.name}</td>
      <td>${m.degree?.name || '-'}</td>
      <td>${m.reportLanguage || '-'}</td>
      <td>${m.reportContentType || '-'}</td>
      <td>
        <button class="btn btn-sm btn-outline-warning" onclick='openEdit(${JSON.stringify(m)})'>Edit</button>
        <button class="btn btn-sm btn-outline-danger" onclick='deleteMajor("${m._id}")'>Delete</button>
      </td>
    </tr>
  `).join('') || '<tr><td colspan="5" class="text-center">No majors found</td></tr>';
}

function openCreate() {
  document.getElementById('modalTitle').innerText = 'Add Major';
  document.getElementById('majorId').value = '';
  document.getElementById('name').value = '';
  document.getElementById('reportLanguage').value = 'English';
  document.getElementById('reportContentType').value = 'Text';
  document.getElementById('allowedLanguages').value = '';
  document.getElementById('contentFeatures').value = '';
  document.getElementById('allowedScriptsRegex').value = '';
  document.getElementById('generationInstruction').value = '';
  document.getElementById('fallbackMessage').value = '';
  document.getElementById('strictLanguageOnly').checked = false;
  document.getElementById('reportSections').value = '';
  setDegreeOptions('degree', '');
  modal.show();
}

function openEdit(m) {
  document.getElementById('modalTitle').innerText = 'Edit Major';
  document.getElementById('majorId').value = m._id;
  document.getElementById('name').value = m.name || '';
  document.getElementById('reportLanguage').value = m.reportLanguage || 'English';
  document.getElementById('reportContentType').value = m.reportContentType || 'Text';
  document.getElementById('allowedLanguages').value = (m.reportPolicy?.allowedLanguages || []).join(', ');
  document.getElementById('contentFeatures').value = (m.reportPolicy?.contentFeatures || []).join(', ');
  document.getElementById('allowedScriptsRegex').value = m.reportPolicy?.allowedScriptsRegex || '';
  document.getElementById('generationInstruction').value = m.reportPolicy?.generationInstruction || '';
  document.getElementById('fallbackMessage').value = m.reportPolicy?.fallbackMessage || '';
  document.getElementById('strictLanguageOnly').checked = m.reportPolicy?.strictLanguageOnly === true;
  document.getElementById('reportSections').value = (m.reportSections && m.reportSections.length) ? JSON.stringify(m.reportSections, null, 2) : '';
  setDegreeOptions('degree', m.degree?._id || m.degree || '');
  modal.show();
}

async function saveMajor() {
  let payload;
  try { payload = buildPayload(); } catch (e) { alert(e.message); return; }

  if (!payload.name || !payload.degree) {
    alert('Name and degree are required');
    return;
  }

  const id = document.getElementById('majorId').value;
  const url = id ? `/api/admin/majors/${id}` : '/api/admin/majors';
  const method = id ? 'PUT' : 'POST';

  const res = await fetch(url, { method, headers, body: JSON.stringify(payload) });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    alert(data.message || 'Save failed');
    return;
  }

  modal.hide();
  loadMajors();
}

async function deleteMajor(id) {
  if (!confirm('Delete this major?')) return;
  await fetch(`/api/admin/majors/${id}`, { method: 'DELETE', headers });
  loadMajors();
}

document.addEventListener('DOMContentLoaded', async () => {
  modal = new bootstrap.Modal(document.getElementById('majorModal'));
  await loadDegrees();
  await loadMajors();
});
```

---

Prepared for handoff.
Date: 2026-03-23
