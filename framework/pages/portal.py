"""Page Objects for the MedPortal UI. Selectors live here; tests only express intent and assertions."""
from playwright.sync_api import Page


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

    def logout(self):
        self.page.click("#logout")
