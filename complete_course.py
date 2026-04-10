import requests
import json
import time
import random
from datetime import datetime

# ==========================================
# CONFIGURATION
# ==========================================

COURSE_ID = ''
USER_ID = ''
COOKIE = ''


# Replace with your fresh headers
HEADERS = {
    'accept': 'application/json, text/plain, */*',
    'accept-language': 'en-GB,en;q=0.9',
    'content-type': 'application/json',
    'hostpath': 'portal.igotkarmayogi.gov.in',
    'locale': 'en',
    'org': 'dopt',
    'rootorg': 'igot',
    'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36',
    'wid': USER_ID,
    # Add your dynamic tokens here
    'authorization': '',
    'cstoken': '',
    'Cookie': COOKIE
}

PROXIES_URL = "https://portal.igotkarmayogi.gov.in/apis/proxies/v8"
PROTECTED_URL = "https://portal.igotkarmayogi.gov.in/apis/protected/v8"

# ==========================================
# HELPER FUNCTIONS
# ==========================================


def get_current_timestamp():
    now = datetime.now()
    ms = now.strftime("%f")[:-3]
    return now.strftime(f"%Y-%m-%d %H:%M:%S:{ms}+0530")


def ensure_enrollment_and_get_batch(course_id):
    """Hits the enrollment endpoint and returns the active batchId."""
    print(f"[*] Verifying enrollment for course: {course_id}")
    url = f"{PROXIES_URL}/learner/course/v4/user/enrollment/details/{USER_ID}"

    payload = {
        "request": {
            "retiredCoursesEnabled": True,
            "courseId": [course_id]
        }
    }

    response = requests.post(url, headers=HEADERS, json=payload)
    if response.status_code == 200:
        data = response.json()
        courses = data.get('result', {}).get('courses', [])
        if courses:
            batch_id = courses[0].get('batchId')
            print(f"    [+] Enrollment confirmed. Active Batch ID: {batch_id}")
            return batch_id
        else:
            print("    [-] Enrollment successful but no batchId returned.")
            return None
    else:
        print(
            f"    [!] Enrollment request failed. HTTP {response.status_code}")
        return None


def fetch_course_info(course_id):
    print(f"[*] Fetching course component tree...")
    url = f"{PROXIES_URL}/extended/content/v1/read/{course_id}"
    response = requests.get(url, headers=HEADERS)
    if response.status_code == 200:
        return response.json()
    else:
        print(
            f"    [!] Failed to fetch course info. HTTP {response.status_code}")
        return None


def extract_components(node, component_list):
    if 'children' in node and isinstance(node['children'], list):
        for child in node['children']:
            extract_components(child, component_list)
    else:
        mime_type = node.get('mimeType', '')
        if mime_type == 'video/mp4':
            node['automation_type'] = 'video'
            component_list.append(node)
        elif mime_type == 'application/pdf':
            node['automation_type'] = 'pdf'
            component_list.append(node)
        elif mime_type == 'application/vnd.sunbird.questionset':
            node['automation_type'] = 'quiz'
            component_list.append(node)

# ==========================================
# COMPLETION HANDLERS
# ==========================================


def mark_content_complete(node, course_id, batch_id):
    content_id = node.get('identifier')
    duration = float(node.get('duration', 0))
    mime_type = node.get('mimeType')
    c_type = node.get('automation_type').upper()

    print(f"[*] Completing {c_type}: {node.get('name')} ({content_id})")

    url = f"{PROXIES_URL}/content-progres/{content_id}"
    payload = {
        "request": {
            "userId": USER_ID,
            "contents": [
                {
                    "contentId": content_id,
                    "batchId": batch_id,
                    "language": "english",
                    "status": 2,
                    "courseId": course_id,
                    "lastAccessTime": get_current_timestamp(),
                    "progressdetails": {
                        "max_size": duration if duration > 0 else 100,
                        "current": [str(duration) if duration > 0 else "100"],
                        "mimeType": mime_type
                    },
                    "completionPercentage": 100
                }
            ]
        }
    }

    response = requests.patch(url, headers=HEADERS, json=payload)
    if response.status_code == 200 and response.json().get('params', {}).get('status') == 'success':
        print(f"    [+] Successfully marked complete!")
    else:
        print(f"    [-] Failed to mark complete. HTTP {response.status_code}")


def submit_quiz(quiz_node, course_id, batch_id):
    quiz_id = quiz_node.get('identifier')
    print(f"[*] Processing QUIZ: {quiz_node.get('name')} ({quiz_id})")

    assessment_url = f"{PROXIES_URL}/assessment/read/{quiz_id}?parentContextId={course_id}"
    res_assessment = requests.get(assessment_url, headers=HEADERS)

    if res_assessment.status_code != 200:
        print(
            f"    [!] Failed to read assessment hierarchy. HTTP {res_assessment.status_code}")
        return

    assessment_data = res_assessment.json().get('result', {}).get('questionSet', {})
    children = assessment_data.get('children', [])

    if not children:
        print("    [-] No questions found inside the assessment.")
        return

    section = children[0]
    section_id = section.get('identifier')
    question_ids = section.get('childNodes', [])

    read_url = f"{PROXIES_URL}/question/read"
    payload_read = {
        "assessmentId": quiz_id,
        "request": {
            "search": {
                "identifier": question_ids
            }
        }
    }

    res_read = requests.post(read_url, headers=HEADERS, json=payload_read)
    if res_read.status_code != 200:
        print(
            f"    [!] Failed to fetch questions. HTTP {res_read.status_code}")
        return

    questions_data = res_read.json().get('result', {}).get('questions', [])

    question_answers = []
    for q in questions_data:
        correct_index = 0
        for opt in q.get('editorState', {}).get('options', []):
            if opt.get('answer') == True:
                correct_index = opt.get('value', {}).get('value')
                break

        time_spent = str(random.randint(15000, 45000))
        question_answers.append({
            "identifier": q.get('identifier'),
            "mimeType": q.get("mimeType", "application/vnd.sunbird.question"),
            "objectType": "Question",
            "question": q.get("name", "Question"),
            "primaryCategory": q.get("primaryCategory", "Single Choice Question"),
            "qType": q.get("qType", "MCQ-SCA"),
            "questionLevel": "",
            "timeTaken": time_spent,
            "timeSpent": time_spent,
            "editorState": {
                "options": [{"index": str(correct_index), "selectedAnswer": True}]
            }
        })

    submit_url = f"{PROTECTED_URL}/user/evaluate/assessment/submit/v4"
    payload_submit = {
        "language": "english",
        "batchId": batch_id,
        "identifier": quiz_id,
        "primaryCategory": quiz_node.get("primaryCategory", "Practice Question Set"),
        "courseId": course_id,
        "isAssessment": True,
        "objectType": "QuestionSet",
        "timeLimit": quiz_node.get("expectedDuration", 300),
        "children": [
            {
                "identifier": section_id,
                "objectType": "QuestionSet",
                "primaryCategory": section.get("primaryCategory", "Practice Question Set"),
                "scoreCutoffType": "AssessmentLevel",
                "children": question_answers
            }
        ]
    }

    res_submit = requests.post(
        submit_url, headers=HEADERS, json=payload_submit)
    if res_submit.status_code == 200:
        print("    [+] Quiz submitted successfully with 100% accuracy!")
    else:
        print(f"    [!] Quiz submission failed. HTTP {res_submit.status_code}")


def submit_completion_survey(course_data):
    content_root = course_data.get('result', {}).get('content', {})
    survey_link = content_root.get('completionSurveyLink')

    if not survey_link:
        print("[-] No completion survey attached to this course.")
        return

    form_id = survey_link.split('/')[-1]
    print(f"\n[*] Processing Final Survey (Form ID: {form_id})")

    fetch_url = f"{PROXIES_URL}/forms/v2/getFormById?formId={form_id}"
    res_fetch = requests.get(fetch_url, headers=HEADERS)

    if res_fetch.status_code != 200:
        print(
            f"    [!] Failed to fetch survey fields. HTTP {res_fetch.status_code}")
        return

    form_json = res_fetch.json().get('result', {}).get('response', {})
    fields = form_json.get('fields', [])

    responses = []
    for field in fields:
        f_type = field.get('fieldType')
        if f_type in ['heading', 'separator']:
            continue

        if f_type == 'radio':
            answer = "5"
        elif f_type == 'text':
            answer = "Excellent course, highly recommended."
        else:
            answer = "Yes"

        responses.append({
            "questionId": field.get('id'),
            "question": field.get('name'),
            "answer": answer,
            "answerType": f_type
        })

    submit_url = f"{PROXIES_URL}/forms/v2/saveFormSubmit"
    payload = {
        "formId": form_id,
        "version": 4,
        "status": "SUBMITTED",
        "responses": responses,
        "contextType": "completionSurvey",
        "contextId": content_root.get('identifier'),
        "contextName": content_root.get('name'),
        "contextOrgId": content_root.get('channel')
    }

    res_submit = requests.post(submit_url, headers=HEADERS, json=payload)
    if res_submit.status_code == 200:
        print("    [+] Survey submitted successfully!")
    else:
        print(
            f"    [!] Survey submission failed. HTTP {res_submit.status_code}")

# ==========================================
# MAIN EXECUTION
# ==========================================


def main():
    # 1. Enroll and get assigned Batch ID
    batch_id = ensure_enrollment_and_get_batch(COURSE_ID)
    if not batch_id:
        print("[!] Cannot proceed without a valid Batch ID. Exiting.")
        return

    # 2. Fetch full course map
    course_data = fetch_course_info(COURSE_ID)
    if not course_data:
        return

    content_root = course_data.get('result', {}).get('content', {})

    all_components = []
    extract_components(content_root, all_components)

    videos = [c for c in all_components if c['automation_type'] == 'video']
    pdfs = [c for c in all_components if c['automation_type'] == 'pdf']
    quizzes = [c for c in all_components if c['automation_type'] == 'quiz']

    print(
        f"\n[*] Found {len(videos)} Videos, {len(pdfs)} PDFs, and {len(quizzes)} Quizzes.\n")

    # 3. Process Videos and PDFs
    for item in videos + pdfs:
        mark_content_complete(item, COURSE_ID, batch_id)
        time.sleep(1.5)

    print("\n[*] Moving on to Assessments...\n")

    # 4. Process Quizzes
    for quiz in quizzes:
        submit_quiz(quiz, COURSE_ID, batch_id)
        time.sleep(3)

    # 5. Submit Final Survey
    submit_completion_survey(course_data)

    print("\n[*] All course components and surveys processed successfully!")


if __name__ == "__main__":
    main()
