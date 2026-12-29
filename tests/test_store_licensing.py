import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QWidget
from licensing import LicenseStore
from store_licensing import StoreLicense, license_from_result
from store_controller import StoreController
from trial_access import TRIAL_KEY


class Operation:
    def __init__(self, result=None, status=1):
        self.status, self.result = status, result
        self.cancelled = False
    def get_results(self):
        return self.result
    def cancel(self):
        self.cancelled = True


class Backend:
    def __init__(self, license):
        self.license = license
        self.purchased = []
        self.product = SimpleNamespace(store_id="REAL-STORE-ID", price=SimpleNamespace(formatted_price="499,00 TL"))
    def add_offline_licenses_changed(self, handler):
        self.handler = handler
        return 1
    def remove_offline_licenses_changed(self, token):
        self.removed = token
    def get_app_license_async(self):
        return Operation(self.license)
    def get_store_product_for_current_app_async(self):
        return Operation(SimpleNamespace(extended_error=0, product=self.product))
    def request_purchase_async(self, identity):
        self.purchased.append(identity)
        return Operation(SimpleNamespace(status=0))


def result(active=True, trial=False, expiration=None):
    return SimpleNamespace(is_active=active, is_trial=trial, expiration_date=expiration)


@pytest.mark.parametrize("factory,allowed", [
    (lambda: StoreLicense(), False),
    (lambda: StoreLicense(True), True),
    (lambda: StoreLicense(False), False),
    (lambda: StoreLicense(True, True, datetime.now(timezone.utc)+timedelta(days=3)), True),
    (lambda: StoreLicense(True, True, datetime.now(timezone.utc)-timedelta(seconds=1)), False),
    (lambda: StoreLicense(True, True), False),
    (lambda: StoreLicense(True, True, datetime(2020,1,1)), False),
])
def test_only_store_entitlement_grants_access(factory, allowed):
    assert factory().access().allowed is allowed


def test_store_mode_never_uses_local_trial_or_signed_setting(tmp_path, monkeypatch):
    monkeypatch.delenv("QUANTORIA_DEVELOPMENT", raising=False)
    settings = QSettings(str(tmp_path/"store.ini"), QSettings.IniFormat)
    settings.setValue("license/signed", "pretend-pro")
    store = LicenseStore(settings, store_enabled=True)
    assert not store.access().allowed
    assert not settings.contains(TRIAL_KEY)
    store.store_license = StoreLicense(True)
    assert store.current().pro and store.access().allowed
    store.store_license = StoreLicense(False)
    assert not store.current().pro and not store.access().allowed
    with pytest.raises(ValueError):
        store.activate(tmp_path/"missing.qlicense")


@pytest.fixture
def controller(tmp_path, monkeypatch):
    monkeypatch.delenv("QUANTORIA_DEVELOPMENT", raising=False)
    app = QApplication.instance() or QApplication([])
    owner = QWidget()
    store = LicenseStore(QSettings(str(tmp_path/"store.ini"), QSettings.IniFormat), store_enabled=True)
    backend = Backend(result(False))
    controller = StoreController(store, owner, backend)
    controller.start()
    yield controller, store, backend, owner
    controller.close()
    owner.close()


def complete_refresh(controller):
    controller._poll() # license
    controller._poll() # product


def test_purchase_uses_store_product_and_requeries_license(controller):
    control, store, backend, owner = controller
    complete_refresh(control)
    assert control.price == "499,00 TL"
    assert not store.access().allowed
    control.purchase()
    assert backend.purchased == ["REAL-STORE-ID"]
    control._poll() # successful purchase reply triggers license refresh
    assert not store.access().allowed
    backend.license = result(True)
    # The in-flight response still says inactive: it must not unlock.
    complete_refresh(control)
    assert not store.access().allowed
    control.refresh()
    complete_refresh(control)
    assert store.access().allowed and store.current().pro


def test_trial_expiration_comes_from_store(controller):
    control, store, backend, owner = controller
    complete_refresh(control)
    expiration = datetime.now(timezone.utc)+timedelta(days=5)
    backend.license = result(True, True, expiration)
    control.refresh()
    complete_refresh(control)
    assert store.access().allowed and store.access().expires_at == expiration
    assert not store.current().pro


def test_failed_query_revokes_access_and_can_retry(controller):
    control, store, backend, owner = controller
    complete_refresh(control)
    store.store_license = StoreLicense(True)
    control.operation = Operation(status=3)
    control.operation_kind = "license"
    control._poll()
    assert not store.access().allowed
    assert control.error
    backend.license = result(True)
    control.refresh()
    complete_refresh(control)
    assert store.access().allowed


def test_pending_purchase_cannot_be_duplicated_and_close_cancels(controller):
    control, store, backend, owner = controller
    complete_refresh(control)
    pending = Operation(status=0)
    backend.request_purchase_async = lambda identity: pending
    control.purchase()
    assert control.busy and not control.can_purchase
    control.purchase()
    assert not pending.cancelled
    control.close()
    assert pending.cancelled and backend.removed == 1


def test_purchase_cancel_does_not_unlock(controller):
    control, store, backend, owner = controller
    complete_refresh(control)
    backend.request_purchase_async = lambda identity: Operation(SimpleNamespace(status=2))
    control.purchase()
    control._poll()
    complete_refresh(control)
    assert not store.access().allowed


def test_store_dialog_offers_purchase_not_license_file(controller):
    from license_dialog import LicenseDialog
    control, store, backend, owner = controller
    owner.store_controller = control
    complete_refresh(control)
    dialog = LicenseDialog(store, owner)
    try:
        assert dialog.buy.isEnabled()
        assert dialog.price.text() == "499,00 TL"
        assert not hasattr(dialog, "activate")
    finally:
        dialog.close()


def test_winrt_hresult_zero_object_is_success_not_truthiness(controller):
    control, store, backend, owner = controller
    backend.get_store_product_for_current_app_async = lambda: Operation(
        SimpleNamespace(extended_error=SimpleNamespace(value=0), product=backend.product))
    complete_refresh(control)
    assert control.can_purchase and control.price == "499,00 TL"


def test_product_hresult_failure_does_not_offer_purchase(controller):
    control, store, backend, owner = controller
    backend.get_store_product_for_current_app_async = lambda: Operation(
        SimpleNamespace(extended_error=SimpleNamespace(value=-1), product=backend.product))
    complete_refresh(control)
    assert not control.can_purchase and control.price == ""


def test_malformed_license_fails_closed_without_ui_exception(controller):
    control, store, backend, owner = controller
    control.operation = Operation(SimpleNamespace())
    control.operation_kind = "license"
    control._poll()
    assert not store.access().allowed and control.error
