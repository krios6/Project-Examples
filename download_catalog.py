## This is a webscraping demo for the University of Chicago course catalog. It extracts course information and saves it to CSV files. The script handles pagination, data extraction, and basic data
"""This Script scrapes the University of Chicago course catalog"""
import csv
import io
import re
import time
from urllib.parse import urljoin
from bs4 import BeautifulSoup
import pandas as pd
import requests


BASE_URL = 'http://collegecatalog.uchicago.edu/'
PROGRAMS_URL = 'http://collegecatalog.uchicago.edu/thecollege/programsofstudy/'

TEST_MODE = False
number_requests = 0


def get_soup(url):
    """Grabs Url and returns soup object"""
    global number_requests

    if number_requests >= 99:
        print("reached request limit.")
        return None

    try:
        response = requests.get(url)
        response.raise_for_status()
        number_requests += 1
        time.sleep(3)
        return BeautifulSoup(response.text, 'html.parser')
    except requests.RequestException as e:
        print(f"Error fetching {url}: {e}")
        return None


def extract_field(field_name, text):
    """Helper function to extract field using regex"""

    pattern = [r'Terms Offered:', r'Equivalent Course\(s\):',
               r'Prerequisite\(s\):', r'Instructor\(s\):', r'Note\(s\):']

    lookaheads = [i for i in pattern if i.replace('\\', '') != field_name]
    regex_pattern = re.compile(
        rf'{field_name}\s*(.*?)\s*(?={"|".join(lookaheads)}|$)',
        re.DOTALL
    )
    match = regex_pattern.search(text)

    if match:
        return match.group(1).strip()
    return ""


def parse_course_page(block):
    """Extracts the 6 required fields from a course page block"""
    title_tag = block.find('p', class_='courseblocktitle')
    if not title_tag:
        return None

    title_text = title_tag.get_text(strip=True).replace('\xa0', ' ')
    course_number = title_text.split('.', 1)[0].strip()

    description_tag = block.find('p', class_='courseblockdesc')
    description = (
        description_tag.get_text(" ", strip=True)
        .replace('\xa0', ' ')
        .replace('\n', ' ')
        if description_tag
        else ""
    )

    detail_tag = block.find_all('p', class_='courseblockdetail')
    detail_text = " ".join([
        d.get_text(" ", strip=True)
        .replace('\xa0', ' ')
        .replace('\n', ' ')
        for d in detail_tag
    ])

    terms_offered = extract_field('Terms Offered:', detail_text)
    equivalent_courses = extract_field(r'Equivalent Course\(s\):', detail_text)
    prerequisites = extract_field(r'Prerequisite\(s\):', detail_text)
    instructors = extract_field(r'Instructor\(s\):', detail_text)

    return {'Course Number': course_number,
            'Description': description,
            'Terms Offered': terms_offered,
            'Equivalent Courses': equivalent_courses,
            'Prerequisites': prerequisites,
            'Instructors': instructors}


def main():
    """Main function to orchestrate scraping and data processing"""
    soup = get_soup(PROGRAMS_URL)
    if not soup:
        return

    programs_link = []

    for a in soup.find_all('a', href=True):
        href = a['href']

        if href.startswith('/thecollege/') and href != '/thecollege/programsofstudy/':
            if '#' not in href and not href.endswith('.pdf'):
                full_url = urljoin(BASE_URL, href)

                if full_url not in programs_link:
                    programs_link.append(full_url)
    if TEST_MODE:
        programs_link = programs_link[:2]
        print(f"Test mode enabled. Processing \
               {len(programs_link)} program pages.")
    else:
        print(f"Found {len(programs_link)} departments to process.")

    courses_data = []

    for link in programs_link:
        print(f"Fetching: {link}")
        dept_soup = get_soup(link)
        if not dept_soup:
            break
        course_blocks = dept_soup.find_all('div', class_='courseblock')

        for block in course_blocks:
            course_data = parse_course_page(block)
            if course_data:
                courses_data.append(course_data)

    if not courses_data:
        print("No courses were found.")
        return

    fields = ['Course Number', 'Description', 'Terms Offered',
              'Equivalent Courses', 'Prerequisites', 'Instructors']

    with open('catalog.csv', mode='w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(courses_data)
    print(f"Scraping complete. {len(courses_data)} courses saved to catalog.csv.")

    unique_courses = {}

    for course in courses_data:
        number = course["Course Number"]
        if number not in unique_courses:
            unique_courses[number] = course

    with open("deduplicated.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(unique_courses.values())

    print(f"{len(unique_courses)} unique courses saved to deduplicated.csv")

    from collections import defaultdict

    dept_counts = defaultdict(int)

    for course in unique_courses.values():
        number = course["Course Number"]
        terms = course["Terms Offered"]

        if not number or not terms:
            continue

        department = number.split()[0]
        quarters = terms.split(",")

        for q in quarters:
            q = q.strip()
            if q:
                dept_counts[(department, q)] += 1

    with open("departments.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Department", "Quarter", "Number of Classes"])
        for (dept, quarter), count in dept_counts.items():
            writer.writerow([dept, quarter, count])

    print("departments.csv created.")

    df = pd.read_csv('departments.csv')
    seasons = ['Autumn', 'Winter', 'Spring', 'Summer']
    pattern = f"({'|'.join(seasons)})"
    df['Quarters'] = df['Quarter'].str.extract(pattern, expand=False, flags=re.IGNORECASE)
    if 'Quarters' in df.columns:
        final_summary = df.dropna(subset=['Quarters']).groupby(
            ['Department', 'Quarters'])['Number of Classes'].sum().reset_index()
        final_summary.to_csv('departments.csv', index=False)
        print(f"Cleaned data saved. Found {len(final_summary)} matches.")
    else:
        print("Error: 'Quarters' column could not be created. "
              "Check your 'Quarter' column data.")


if __name__ == "__main__":
    main()
