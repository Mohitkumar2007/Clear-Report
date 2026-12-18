"""Small, attributed public-domain snapshots, separate from patient evidence.

Only NLM health-topic summaries and Medical Test content are included. These
are source snapshots, not independently clinically reviewed guidance. Never
put these passages into the patient's sources, observations or reference ranges.
"""

from datetime import date, timedelta
from hashlib import sha256

SNAPSHOT_DATE = date(2026, 12, 18)
MAX_AGE = timedelta(days=90)
ATTRIBUTION = 'Source: MedlinePlus, National Library of Medicine.'
LICENSE_URL = 'https://medlineplus.gov/about/using/usingcontent/'

TOPICS = {
    'glucose': {
        'title': 'Blood glucose',
        'question': 'What is blood glucose and how does insulin help?',
        'url': 'https://medlineplus.gov/bloodglucose.html',
        'passages': [
            "Blood glucose, or blood sugar, is the main sugar found in your blood. It is your body's primary source of energy.",
            'When your blood glucose goes up, it signals your pancreas to release insulin. Insulin is a hormone that helps the glucose get into your cells to be used for energy.',
            'Your blood glucose targets may be different, depending on your age, any additional health problems you have, and other factors. Talk with your health care team about the best target range for you.',
        ],
    },
    'hba1c': {
        'title': 'HbA1c and average glucose',
        'question': 'What does an HbA1c test measure?',
        'url': 'https://medlineplus.gov/lab-tests/hemoglobin-a1c-hba1c-test/',
        'passages': [
            'A hemoglobin A1C (HbA1C) test is a blood test that shows your average level of blood glucose, also called blood sugar, over the past two to three months.',
            'Glucose in your blood sticks to hemoglobin, a protein in your red blood cells. As your blood glucose levels increase, more of your hemoglobin will be coated with glucose.',
            "The ranges are just a guide to what is normal. What's normal for you depends on your health, age, and other factors. Ask your provider what A1C percentage is healthy for you.",
        ],
    },
    'hemoglobin': {
        'title': 'Hemoglobin and red blood cells',
        'question': 'What is hemoglobin and what does the test measure?',
        'url': 'https://medlineplus.gov/lab-tests/hemoglobin-test/',
        'passages': [
            'A hemoglobin test measures the levels of hemoglobin in your blood. Hemoglobin is an iron-rich protein in your red blood cells. It carries oxygen from your lungs to the rest of your body.',
            'A hemoglobin test is not the same as a hemoglobin A1C test. The A1C test is used to check your average blood glucose (blood sugar).',
            'To understand your hemoglobin results, your provider will also consider your symptoms, medical history, and the results of other blood tests.',
        ],
    },
    'creatinine': {
        'title': 'Creatinine and kidney tests',
        'question': 'What is creatinine and why is it measured?',
        'url': 'https://medlineplus.gov/lab-tests/creatinine-test/',
        'passages': [
            "This test measures creatinine levels in a sample of your blood and/or urine (pee). Creatinine is a normal waste product in your body. It's made when you use your muscles and some of the muscle tissue breaks down.",
            'Normally, your kidneys filter creatinine from your blood and remove it from your body in your urine.',
            "Creatinine testing alone isn't the best way to check how well your kidneys are working. That's because people make different amounts creatinine depending on how much muscle they have, the foods they eat, their age, and how active they are.",
        ],
    },
    'cholesterol': {
        'title': 'Cholesterol and lipid tests',
        'question': 'What does a cholesterol test measure?',
        'url': 'https://medlineplus.gov/lab-tests/cholesterol-levels/',
        'passages': [
            'A cholesterol test is a blood test that measures the amount of cholesterol and triglycerides (a type of fat) in your blood.',
            "Cholesterol is a waxy, fat-like substance that's found in your blood and every cell of your body. Your body needs some cholesterol to make hormones, vitamin D, and substances that help you digest foods.",
            "A healthy cholesterol level for you may depend on your age, family history, lifestyle, and other risk factors for heart disease, such as high triglyceride levels. Your provider can explain what's right for you.",
        ],
    },
    'lab-results': {
        'title': 'Understanding lab results',
        'question': 'What is a reference range and how should lab results be read?',
        'url': 'https://medlineplus.gov/lab-tests/how-to-understand-your-lab-results/',
        'passages': [
            'A reference range is a set of numbers that form the high and low ends of the range of results that\'s considered to be normal. The ranges are based on the test results from large groups of healthy people.',
            "A test result that is within a reference range isn't always a guarantee of good health. Some people with health problems can have results that are considered \"normal.\"",
            "To find out how your test results compare with the normal range, you need to check the reference range listed on your lab report. You can't compare your results to reference ranges that you might find elsewhere.",
        ],
    },
}


def snapshot_current(today=None):
    age = (today or date.today()) - SNAPSHOT_DATE
    return timedelta(0) <= age <= MAX_AGE


def source_metadata(topic_id):
    topic = TOPICS[topic_id]
    return {
        'id': topic_id, 'title': topic['title'], 'url': topic['url'],
        'publisher': 'MedlinePlus, National Library of Medicine',
        'jurisdiction': 'United States', 'language': 'en',
        'snapshot_date': SNAPSHOT_DATE.isoformat(),
        'snapshot_sha256': sha256('\n'.join(topic['passages']).encode()).hexdigest(),
        'license': 'NLM public-domain health-topic summary / Medical Test information',
        'license_url': LICENSE_URL, 'clinically_reviewed_by_clearreport': False,
    }
