import hashlib
import mimetypes
import os
import uuid
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import SuspiciousFileOperation
from django.core.mail import send_mail
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils._os import safe_join
from django.views.decorators.cache import cache_control
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .models import *


# =====================================================================
#  HELPERS  (chhote madadgaar functions, baaki views inhe use karte hain)
# =====================================================================

def admin_required(view):
    """Sirf logged-in admin hi andar aa sakta hai, warna admin login page."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if 'adminid' not in request.session:
            return redirect('adminlogin')
        return view(request, *args, **kwargs)
    return wrapper


def student_required(view):
    """Sirf logged-in student hi andar aa sakta hai, warna student login page."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.session.get('studentid'):
            return redirect('student_login')
        return view(request, *args, **kwargs)
    return wrapper


def password_ok(obj, raw_password):
    """
    Password check karta hai.
    - Naye (hashed) passwords: check_password se verify.
    - Purane plain-text passwords: ek baar match hone par automatically
      hash mein badal deta hai, taaki purane test users ka login na toote.
    """
    stored = obj.password or ''
    if stored.startswith('pbkdf2_'):
        return check_password(raw_password, stored)
    if raw_password and stored == raw_password:
        obj.password = make_password(raw_password)
        obj.save(update_fields=['password'])
        return True
    return False


def to_int(value, default=None):
    """'' ya galat text aaye toh crash hone ki jagah default de do."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def get_login_student(request):
    sid = request.session.get('studentid')
    if sid:
        return tbl_student.objects.filter(sid=sid).first()
    return None

# Student ke uploaded documents wale fields
FILE_FIELDS = ('hs_marksheet', 'inter_marksheet', 'adhar_photo', 'profile_pic', 'sign')
ALLOWED_UPLOAD_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.pdf')
MAX_UPLOAD_BYTES = 2 * 1024 * 1024          # 2 MB
INLINE_TYPES = ('image/jpeg', 'image/png', 'application/pdf')


def validate_upload(uploaded):
    """Galat type ya bahut badi file ho toh error text deta hai, sahi ho toh None."""
    ext = os.path.splitext(uploaded.name)[1].lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        return f"{uploaded.name}: only JPG, PNG or PDF files are allowed."
    if uploaded.size > MAX_UPLOAD_BYTES:
        return f"{uploaded.name}: file is too large (maximum 2 MB)."
    return None


def protected_media(request, path):
    """
    Uploaded documents ab public nahi hain.
    Dekh sakte hain: admin (ya Django staff) aur us file ka apna student.
    Baaki sabko 404 (taaki pata bhi na chale ki file hai ya nahi).
    """
    allowed = 'adminid' in request.session or request.user.is_staff
    if not allowed:
        student = get_login_student(request)
        if student:
            owned = {getattr(student, f).name for f in FILE_FIELDS if getattr(student, f)}
            allowed = path in owned
    if not allowed:
        raise Http404

    try:
        full_path = safe_join(settings.MEDIA_ROOT, path)       # ../ jaise tricks rok deta hai
    except SuspiciousFileOperation:
        raise Http404
    if not os.path.isfile(full_path):
        raise Http404

    content_type = mimetypes.guess_type(full_path)[0] or 'application/octet-stream'
    safe_to_show = content_type in INLINE_TYPES
    response = FileResponse(open(full_path, 'rb'), content_type=content_type,
                            as_attachment=not safe_to_show,
                            filename=os.path.basename(full_path))
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, no-store'
    response['Content-Security-Policy'] = 'sandbox'
    return response



# =====================================================================
#  PUBLIC PAGES
# =====================================================================

def home(request):
    return render(request, 'student/home.html')


def login(request):
    return render(request, 'student/login.html')


def availcourses(request):
    return render(request, 'admin/availcourses.html')


def about(request):
    return render(request, 'admin/about.html')


def contact(request):
    return render(request, 'admin/contact.html')


# =====================================================================
#  ADMIN: login / logout
# =====================================================================

def adminlogin(request):
    return render(request, 'admin/adminlogin.html')


def loginsave(request):
    if request.method != "POST":
        return redirect('adminlogin')

    username = (request.POST.get('username') or '').strip()
    password = request.POST.get('password') or ''
    user = Login.objects.filter(username__iexact=username).first()

    if user and (user.status or '').strip().lower() == 'active' and password_ok(user, password):
        request.session['adminid'] = user.username
        return redirect('dashboard')

    messages.error(request, 'Invalid username or password')
    return redirect('adminlogin')


def logout(request):
    request.session.flush()          # session ka saara data hata do
    return redirect('adminlogin')


@cache_control(no_cache=True, must_revalidate=True, no_store=True)
@admin_required
def dashboard(request):
    context = {
        'total_sessions': Session.objects.count(),
        'total_courses': tbl_course.objects.count(),
        'total_students': tbl_student.objects.count(),
        'pending_count': tbl_student.objects.filter(application_status='Pending').count(),
        'verified_count': tbl_student.objects.filter(application_status='Approved').count(),
        'paid_count': tbl_student.objects.filter(fees_status='Paid').count(),
        'recent': tbl_student.objects.order_by('-sid')[:5],
    }
    return render(request, 'admin/dashboard.html', context)


@admin_required
def adminlayout(request):
    return render(request, 'admin/adminlayout.html')


# =====================================================================
#  ADMIN: sessions
# =====================================================================

@admin_required
def addsession(request):
    if request.method == "POST":
        session_name = request.POST.get('session_name')
        if Session.objects.filter(session_name=session_name).exists():
            messages.error(request, 'Session Already Exists')
        else:
            Session.objects.create(session_name=session_name, create_at=timezone.now())
            messages.success(request, 'Session Added Successfully')
        return redirect('addsession')
    return render(request, 'admin/addsession.html')


@admin_required
def showsession(request):
    ab = Session.objects.all()
    return render(request, 'admin/showsession.html', {'ab': ab})


@admin_required
def editsession(request, id):
    ab = get_object_or_404(Session, id=id)
    if request.method == "POST":
        ab.session_name = request.POST.get('session_name')
        ab.save()
        return redirect('showsession')
    return render(request, 'admin/editsession.html', {'ab': ab})


@admin_required
def deletesession(request, id):
    get_object_or_404(Session, id=id).delete()
    return redirect('showsession')


# =====================================================================
#  ADMIN: courses
# =====================================================================

@admin_required
def addcourse(request):
    if request.method == "POST":
        session_name = request.POST.get('session_name')
        course_name = request.POST.get('course_name')
        if tbl_course.objects.filter(session_name=session_name, course_name=course_name).exists():
            messages.error(request, 'Course Already Exists')
        else:
            tbl_course.objects.create(
                session_name=session_name,
                course_name=course_name,
                duration=request.POST.get('duration'),
                course_fees=to_int(request.POST.get('course_fees'), 0),
                create_at=timezone.now(),
            )
            messages.success(request, 'Course Added Successfully')
        return redirect('addcourse')

    ab = Session.objects.all()
    return render(request, 'admin/addcourse.html', {'ab': ab})


@admin_required
def showcourse(request):
    ab = tbl_course.objects.all()
    return render(request, 'admin/showcourse.html', {'ab': ab})


@admin_required
def editcourse(request, id):
    ab = get_object_or_404(tbl_course, id=id)
    sessions = Session.objects.all()
    if request.method == "POST":
        ab.session_name = request.POST.get("session_name")
        ab.course_name = request.POST.get("course_name")
        ab.duration = request.POST.get("duration")
        ab.course_fees = to_int(request.POST.get("course_fees"), ab.course_fees)
        ab.save()
        return redirect("showcourse")
    return render(request, "admin/editcourse.html", {"ab": ab, "sessions": sessions})


@admin_required
def deletecourse(request, id):
    get_object_or_404(tbl_course, id=id).delete()
    return redirect('showcourse')


# =====================================================================
#  ADMIN: students (view / update / delete). Student khud register karta hai.
# =====================================================================

@admin_required
def showuser(request):
    student = tbl_student.objects.all()
    return render(request, 'admin/showuser.html', {"student": student})


@admin_required
def edituser(request, id):
    ab = get_object_or_404(tbl_student, sid=id)
    if request.method == "POST":
        # Sirf wahi fields badlo jo form sach mein bhejta hai (baaki jaise the waise rahein)
        for field in ('name', 'course', 'session', 'dob', 'fees_status', 'application_status'):
            value = request.POST.get(field)
            if value is not None:
                setattr(ab, field, value.strip())

        new_email = (request.POST.get("emailaddress") or '').strip()
        if new_email and new_email.lower() != ab.emailaddress.lower():
            if tbl_student.objects.filter(emailaddress__iexact=new_email).exclude(sid=ab.sid).exists():
                messages.error(request, "Another student already uses this email.")
                return redirect("edituser", id=ab.sid)
            ab.emailaddress = new_email

        ab.contact_no = to_int(request.POST.get("contact_no"), ab.contact_no)
        ab.fees = to_int(request.POST.get("fees"), ab.fees)
        ab.save()
        messages.success(request, "Student updated.")
        return redirect("showuser")
    return render(request, "admin/edituser.html", {"student": ab})


@admin_required
def deleteuser(request, id):
    get_object_or_404(tbl_student, sid=id).delete()
    return redirect('showuser')


# =====================================================================
#  ADMIN: document review (approve / reject)
# =====================================================================

@admin_required
def reviewstudent(request):
    ab = tbl_student.objects.exclude(application_status='Not Applied')
    return render(request, 'admin/reviewstudent.html', {'ab': ab})


@admin_required
def details_review(request, emailaddress):
    data = get_object_or_404(tbl_student, emailaddress=emailaddress)
    return render(request, 'admin/details_review.html', {'data': data})


@admin_required
@require_POST
def verify(request, emailaddress):
    data = get_object_or_404(tbl_student, emailaddress=emailaddress)
    data.application_status = "Approved"
    data.save()
    messages.success(request, f"{data.name} approved.")
    return redirect('reviewstudent')


@admin_required
@require_POST
def reject(request, emailaddress):
    data = get_object_or_404(tbl_student, emailaddress=emailaddress)
    data.application_status = "Rejected"
    data.save()
    messages.warning(request, f"{data.name} rejected.")
    return redirect('reviewstudent')


@admin_required
def Pending_student(request):
    ab = tbl_student.objects.filter(application_status='Pending')
    return render(request, 'admin/pending_student.html', {'ab': ab})


@admin_required
def verfied_student(request):
    ab = tbl_student.objects.filter(application_status='Approved')
    return render(request, 'admin/verified_student.html', {'ab': ab})


@admin_required
def pending_fees(request):
    ab = tbl_student.objects.filter(application_status='Approved').exclude(fees_status='Paid')
    return render(request, 'admin/pending_fees.html', {'ab': ab})


@admin_required
def verified_fees(request):
    ab = tbl_student.objects.filter(fees_status='Paid')
    return render(request, 'admin/verified_fees.html', {'ab': ab})


# =====================================================================
#  STUDENT ZONE
# =====================================================================

def student_login(request):
    if request.method == "POST":
        emailaddress = (request.POST.get('emailaddress') or '').strip()
        password = request.POST.get('password') or ''

        user = tbl_student.objects.filter(emailaddress__iexact=emailaddress).first()
        if user and password_ok(user, password):
            request.session['studentid'] = user.sid
            request.session['name'] = user.name            # sidebar mein dikhane ke liye
            request.session['email'] = user.emailaddress
            return redirect('apply1')

        messages.error(request, 'Invalid email or password')
        return redirect('student_login')

    return render(request, 'student/student_login.html')


def student_register(request):
    """Student khud apna account banata hai (admin ko kuch bharna nahi padta)."""
    if request.method == "POST":
        form = request.POST
        name = (form.get('name') or '').strip()
        email = (form.get('emailaddress') or '').strip()
        mobile = (form.get('contact_no') or '').strip()
        gender = form.get('gender') or ''
        dob = form.get('dob') or ''
        password = form.get('password') or ''
        confirm = form.get('confirm_password') or ''

        error = None
        if not (name and email and mobile and gender and dob and password):
            error = 'Please fill all the fields.'
        elif not (mobile.isdigit() and len(mobile) == 10):
            error = 'Mobile number must be exactly 10 digits.'
        elif len(password) < 6:
            error = 'Password must be at least 6 characters.'
        elif password != confirm:
            error = 'Passwords do not match.'
        elif tbl_student.objects.filter(emailaddress__iexact=email).exists():
            error = 'An account with this email already exists. Please login.'

        if error:
            messages.error(request, error)
            return render(request, 'student/student_register.html', {'form': form})

        student = tbl_student.objects.create(
            name=name,
            emailaddress=email,
            password=make_password(password),
            contact_no=int(mobile),
            gender=gender,
            dob=dob,
            adhar_no='',
            course='',
            course_duration='',
            hs_percentage='',
            application_status='Not Applied',
            fees_status='Unpaid',
        )

        request.session['studentid'] = student.sid
        request.session['name'] = student.name
        request.session['email'] = student.emailaddress

        body = (f"Dear {name},\n\nYour account on the Biotech Park Admission Portal has been created.\n"
                f"Login ID: {email}\n\nNext: login, fill your application and upload your documents.\n\n"
                "Regards,\nBiotech Park Admission Team\n")
        try:
            send_mail("Welcome to Biotech Park Admission Portal", body,
                      settings.DEFAULT_FROM_EMAIL, [email])
        except Exception:
            pass   # email na jaye toh bhi account ban jana chahiye

        messages.success(request, 'Account created! Now fill your application details.')
        return redirect('apply1')

    return render(request, 'student/student_register.html', {'form': {}})


def student_logout(request):
    request.session.flush()
    return redirect('student_login')


@student_required
def studentdash(request):
    student = get_login_student(request)
    return render(request, 'student/studentdash.html', {'student': student})


@student_required
def apply1(request):
    data = get_login_student(request)
    if not data:
        return redirect('student_login')

    if request.method == "POST":
        data.f_name = request.POST.get('f_name')
        data.m_name = request.POST.get('m_name')
        data.address = request.POST.get('address')
        data.adhar_no = request.POST.get('adhar_no') or ''
        data.session = request.POST.get('session')
        data.course = request.POST.get('course') or ''
        data.name = (request.POST.get('name') or '').strip() or data.name

        # Course chunte hi uski duration aur fees apne aap bhar do
        chosen = (tbl_course.objects.filter(course_name=data.course, session_name=data.session).first()
                  or tbl_course.objects.filter(course_name=data.course).first())
        if chosen:
            data.course_duration = chosen.duration
            data.fees = chosen.course_fees

        data.save()
        request.session['name'] = data.name
        return redirect('apply2')

    context = {
        'ab': tbl_course.objects.all(),
        'ad': Session.objects.all(),
        'data': data,
    }
    return render(request, 'student/apply1.html', context)


@student_required
def apply2(request):
    data = get_login_student(request)
    if not data:
        return redirect('student_login')

    if request.method == "POST":
        data.hs_percentage = request.POST.get('hs_percentage') or ''
        data.inter_percentage = request.POST.get('inter_percentage')

        # Pehle saari files check karo, ek bhi galat ho toh kuch save nahi hota
        for field in FILE_FIELDS:
            uploaded = request.FILES.get(field)
            if uploaded:
                problem = validate_upload(uploaded)
                if problem:
                    messages.error(request, problem)
                    return redirect('apply2')

        # File tabhi badlo jab nayi file aayi ho (warna purani file None se overwrite ho jati thi)
        for field in FILE_FIELDS:
            uploaded = request.FILES.get(field)
            if uploaded:
                setattr(data, field, uploaded)

        data.application_status = 'Pending'      # admin ke 'Pending' wale page mein dikhega
        data.save()
        messages.success(request, 'Application submitted. Wait for admin approval.')
        return redirect('studentdash')

    return render(request, 'student/apply2.html', {'data': data})


@student_required
def student_fees_payment(request):
    student = get_login_student(request)
    if not student:
        return redirect('student_login')

    course = tbl_course.objects.filter(course_name=student.course).first()
    student.course_fees = course.course_fees if course else student.fees   # sirf dikhane ke liye

    return render(request, 'student/student_fees_payment.html', {'student': student})


@student_required
def student_enrolled_course(request):
    student = get_login_student(request)
    if not student:
        return redirect('student_login')
    return render(request, "student/student_enrolled_course.html", {"student": student})


# =====================================================================
#  PAYU PAYMENT  (key/salt na ho toh Demo mode chalta hai)
# =====================================================================

def payu_is_configured():
    return bool(settings.PAYU_KEY and settings.PAYU_SALT)


@student_required
def payu_payment(request):
    student = get_login_student(request)
    if not student:
        return redirect("student_login")

    if student.application_status != "Approved":
        messages.error(request, "Your documents are not approved yet.")
        return redirect("student_fees_payment")

    if student.fees_status == "Paid":
        messages.success(request, "Fees already paid.")
        return redirect("student_enrolled_course")

    course = tbl_course.objects.filter(course_name=student.course).first()
    if course:
        amount = str(course.course_fees)
        productinfo = course.course_name
    else:
        amount = "1.00"                  # test ke liye dummy amount
        productinfo = "Admission Fee"

    # PayU ki key/salt set nahi hai (jaise kisi ne project abhi download kiya) -> Demo payment
    if not payu_is_configured():
        return render(request, "student/demo_payment.html", {
            "student": student,
            "amount": amount,
            "productinfo": productinfo,
        })

    key = settings.PAYU_KEY
    salt = settings.PAYU_SALT
    txnid = "TXN" + uuid.uuid4().hex[:10].upper()
    firstname = student.name
    email = student.emailaddress
    phone = str(student.contact_no)

    hash_string = f"{key}|{txnid}|{amount}|{productinfo}|{firstname}|{email}|||||||||||{salt}"
    hashh = hashlib.sha512(hash_string.encode()).hexdigest().lower()

    student.payment_id = txnid
    student.fees_status = "Pending"
    student.save()

    context = {
        "payu_url": settings.PAYU_URL,
        "key": key,
        "txnid": txnid,
        "amount": amount,
        "productinfo": productinfo,
        "firstname": firstname,
        "email": email,
        "phone": phone,
        "surl": request.build_absolute_uri("/payment_success/"),
        "furl": request.build_absolute_uri("/payment_failure/"),
        "hash": hashh,
    }
    return render(request, "student/payu_redirect.html", context)


@student_required
@require_POST
def demo_payment_confirm(request):
    """Demo mode: asli paisa nahi katta. Sirf tab chalta hai jab PayU configured NAHI hai."""
    if payu_is_configured():
        return redirect("student_fees_payment")

    student = get_login_student(request)
    if not student or student.application_status != "Approved":
        messages.error(request, "Your documents are not approved yet.")
        return redirect("student_fees_payment")
    if student.fees_status == "Paid":
        return redirect("student_enrolled_course")

    course = tbl_course.objects.filter(course_name=student.course).first()
    amount = course.course_fees if course else (student.fees or 0)
    txnid = "DEMO" + uuid.uuid4().hex[:10].upper()

    student.fees_status = "Paid"
    student.payment_id = txnid
    student.payment_date = timezone.now()
    student.save()
    tbl_payment.objects.create(
        student_email=student.emailaddress,
        student_name=student.name,
        course=student.course,
        txnid=txnid,
        payu_payment_id=txnid,
        amount=to_int(amount, 0),
        payment_status="Success (Demo)",
    )
    messages.success(request, "Demo payment successful (no real money was charged).")
    return redirect("student_enrolled_course")


def _payu_response_is_genuine(post):
    """
    PayU jab wapas bhejta hai toh ek 'hash' bhi bhejta hai. Hum wahi hash khud
    banake match karte hain, taaki koi nakli success request bhejke fees
    'Paid' na kar sake.
    """
    received = (post.get("hash") or "").lower()
    if not received:
        return False
    additional = post.get("additionalCharges")
    parts = [
        settings.PAYU_SALT, post.get("status", ""),
        "", "", "", "", "", "", "", "", "", "",
        post.get("email", ""), post.get("firstname", ""),
        post.get("productinfo", ""), post.get("amount", ""),
        post.get("txnid", ""), settings.PAYU_KEY,
    ]
    if additional:
        parts.insert(0, additional)
    expected = hashlib.sha512("|".join(parts).encode()).hexdigest().lower()
    return received == expected


@csrf_exempt
def payment_success(request):
    if request.method != "POST":
        return redirect("student_fees_payment")

    txnid = request.POST.get("txnid")
    mihpayid = request.POST.get("mihpayid")
    status = request.POST.get("status")

    student = tbl_student.objects.filter(payment_id=txnid).first()
    if not student:
        return redirect("student_login")

    # Login session PayU se wapas aate waqt kabhi-kabhi nahi milta, isliye dobara set karte hain
    request.session['studentid'] = student.sid
    request.session['name'] = student.name
    request.session['email'] = student.emailaddress

    if status == "success" and _payu_response_is_genuine(request.POST):
        student.fees_status = "Paid"
        student.payment_date = timezone.now()
        if mihpayid:
            student.payment_id = mihpayid
        student.save()

        try:
            paid_amount = int(float(request.POST.get("amount") or 0))
        except ValueError:
            paid_amount = 0
        tbl_payment.objects.create(
            student_email=student.emailaddress,
            student_name=student.name,
            course=student.course,
            txnid=txnid,
            payu_payment_id=mihpayid,
            amount=paid_amount,
            payment_status="Success",
        )
        messages.success(request, "Payment Successful.")
        return redirect("student_enrolled_course")

    student.fees_status = "Failed"
    student.save()
    messages.error(request, "Payment Failed.")
    return redirect("student_fees_payment")


@csrf_exempt
def payment_failure(request):
    txnid = request.POST.get("txnid")
    student = tbl_student.objects.filter(payment_id=txnid).first()
    if student:
        request.session['studentid'] = student.sid
        request.session['name'] = student.name
        request.session['email'] = student.emailaddress
        student.fees_status = "Failed"
        student.save()
    messages.error(request, "Payment Failed.")
    return redirect("student_fees_payment" if student else "student_login")
