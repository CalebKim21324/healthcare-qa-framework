"""End-to-end UI tests for MedPortal with Playwright (Page Object pattern)."""
import pytest
from playwright.sync_api import Page, expect

from framework.config import settings
from framework.utils.phi import find_unmasked_ssns

pytestmark = pytest.mark.ui


class LoginPage:
    def __init__(self, page: Page):
        self.page = page

    def open(self):
        self.page.goto("/")
        return self

    def login(self, username: str, password: str):
        self.page.fill("#username", username)
        self.page.fill("#password", password)
        self.page.click("#login-btn")


class PatientsPage:
    def __init__(self, page: Page):
        self.page = page
        self.rows = page.get_by_test_id("patient-row")

    def search(self, last_name: str):
        self.page.fill("#search", last_name)
        self.page.click("#search-btn")


def test_successful_login_shows_patient_list(page: Page):
    LoginPage(page).open().login(settings.viewer_user, settings.viewer_password)
    expect(page).to_have_url(f"{settings.portal_url}/patients")
    expect(page.locator("#welcome")).to_contain_text("viewer")
    expect(PatientsPage(page).rows.first).to_be_visible()


def test_invalid_login_shows_error(page: Page):
    LoginPage(page).open().login(settings.viewer_user, "wrong-password")
    expect(page.locator("#error")).to_be_visible()
    expect(page).not_to_have_url(f"{settings.portal_url}/patients")


def test_unauthenticated_user_is_redirected_to_login(page: Page):
    page.goto("/patients")
    expect(page.locator("#login-btn")).to_be_visible()


def test_search_filters_patients(page: Page):
    LoginPage(page).open().login(settings.viewer_user, settings.viewer_password)
    patients = PatientsPage(page)
    patients.search("Hopper")
    expect(patients.rows).to_have_count(1)
    expect(patients.rows.first).to_contain_text("Grace Hopper")


def test_patient_table_masks_ssn(page: Page):
    LoginPage(page).open().login(settings.viewer_user, settings.viewer_password)
    expect(PatientsPage(page).rows.first).to_be_visible()
    assert find_unmasked_ssns(page.content()) == []
