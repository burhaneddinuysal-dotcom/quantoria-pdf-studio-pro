"""Nonblocking StoreContext integration on the Qt owner window thread."""
import time
from PySide6.QtCore import QObject, QTimer, Signal, Qt
from store_licensing import StoreLicense, has_package_identity, license_from_result


class StoreController(QObject):
    changed = Signal()
    message = Signal(str)
    invalidated = Signal()

    def __init__(self, store, owner, backend=None):
        super().__init__(owner)
        self.store, self.owner = store, owner
        self.context = None
        self.product = None
        self.price = ""
        self.operation = None
        self.operation_kind = ""
        self.started = 0
        self.event_token = None
        self._sta_initialized = False
        self._backend = backend
        self.poll = QTimer(self)
        self.poll.setInterval(50)
        self.poll.timeout.connect(self._poll)
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(60000)
        self.refresh_timer.timeout.connect(self.refresh)
        self.invalidated.connect(self.refresh, Qt.QueuedConnection)
        self.available = False
        self.error = ""
        self.notice = ""

    @property
    def busy(self):
        return self.operation is not None

    @property
    def can_purchase(self):
        return self.available and self.product is not None and not self.busy

    def start(self):
        try:
            if self._backend is not None:
                self.context = self._backend
            else:
                if not has_package_identity():
                    raise RuntimeError("Satın almak için uygulamanın Microsoft Store sürümünü kurun.")
                from winrt.runtime import init_apartment, ApartmentType
                init_apartment(ApartmentType.SINGLE_THREADED)
                self._sta_initialized = True
                from winrt.windows.services.store import StoreContext
                from winrt.runtime.interop import initialize_with_window
                self.context = StoreContext.get_default()
                initialize_with_window(self.context, int(self.owner.winId()))
            self.event_token = self.context.add_offline_licenses_changed(
                lambda *_: self.invalidated.emit())
            self.available = True
            self.refresh_timer.start()
            self.refresh()
        except Exception as exc:
            self._fail(str(exc) if isinstance(exc, RuntimeError) else
                       "Microsoft Store bağlantısı kurulamadı. Store kurulumunu ve Windows güncellemelerini kontrol edin.")

    def _begin(self, kind, operation):
        self.operation_kind, self.operation = kind, operation
        self.started = time.monotonic()
        self.poll.start()
        self.changed.emit()

    def refresh(self):
        if self.busy or not self.available:
            return
        try:
            self._begin("license", self.context.get_app_license_async())
        except Exception:
            self._fail("Microsoft Store lisansı okunamadı. İnternet bağlantısını ve Store hesabını kontrol edin.")

    def purchase(self):
        if not self.can_purchase:
            self._notify("Satın alma henüz hazır değil. Önce Microsoft Store bağlantısını yenileyin.")
            return
        try:
            # Product identity comes from StoreContext, never from user settings.
            self._begin("purchase", self.context.request_purchase_async(self.product.store_id))
        except Exception:
            self._notify("Microsoft Store satın alma penceresi açılamadı.")
            self.changed.emit()

    def _poll(self):
        if self.operation is None:
            return
        try:
            status = int(self.operation.status)
            if status == 0:
                limit = 600 if self.operation_kind == "purchase" else 60
                if time.monotonic() - self.started < limit:
                    return
                try:
                    self.operation.cancel()
                except Exception:
                    pass
                raise TimeoutError()
            if status != 1:  # AsyncStatus.COMPLETED
                raise RuntimeError()
            result = self.operation.get_results()
        except Exception:
            kind = self.operation_kind
            self.operation = None
            self.poll.stop()
            if kind == "license":
                self._fail("Microsoft Store lisansı doğrulanamadı. Lisansı yenileyin.")
            else:
                self._notify("Microsoft Store işlemi tamamlanamadı. Tekrar deneyebilirsiniz.")
                self.changed.emit()
            return
        kind = self.operation_kind
        self.operation = None
        self.poll.stop()
        try:
            self._complete(kind, result)
        except Exception:
            if kind == "license":
                self._fail("Microsoft Store lisans yanıtı okunamadı. Lisansı yenileyin.")
            else:
                self.product, self.price = None, ""
                self._notify("Microsoft Store ürün veya satın alma yanıtı okunamadı.")
                self.changed.emit()

    def _complete(self, kind, result):
        if kind == "license":
            self.store.store_license = license_from_result(result)
            if self.error and self.notice == self.error:
                self.notice = ""
            self.error = ""
            self.changed.emit()
            try:
                self._begin("product", self.context.get_store_product_for_current_app_async())
            except Exception:
                self._notify("Store ürün bilgisi alınamadı. Lisans durumu korunuyor.")
        elif kind == "product":
            if getattr(result.extended_error, "value", result.extended_error) != 0 or result.product is None:
                self.product, self.price = None, ""
                self._notify("Bu uygulama için Store ürün kaydı bulunamadı. Store kurulumunu kontrol edin.")
            else:
                self.product = result.product
                self.price = self.product.price.formatted_price
            self.changed.emit()
        elif kind == "purchase":
            # Purchase status alone never unlocks the app; always re-read its license.
            status = int(result.status)
            if status in (0, 1):  # SUCCEEDED / ALREADY_PURCHASED
                self._notify("Satın alma sonucu alındı. Microsoft Store lisansı doğrulanıyor.")
            elif status == 2:
                self._notify("Satın alma tamamlanmadı. Herhangi bir erişim değişikliği yapılmadı.")
            else:
                self._notify("Satın alma tamamlanamadı. Microsoft Store bağlantısını kontrol edin.")
            self.refresh()

    def _notify(self, message):
        self.notice = message
        self.message.emit(message)

    def _fail(self, reason):
        self.error = reason
        self.store.store_license = StoreLicense(reason=reason)
        self.changed.emit()
        self._notify(reason)

    def close(self):
        self.available = False
        self.poll.stop()
        self.refresh_timer.stop()
        if self.operation is not None:
            try:
                self.operation.cancel()
            except Exception:
                pass
            self.operation = None
        if self.context is not None and self.event_token is not None:
            try:
                self.context.remove_offline_licenses_changed(self.event_token)
            except Exception:
                pass
        self.context = self.product = None
        if self._sta_initialized:
            from winrt.runtime import uninit_apartment
            uninit_apartment()
            self._sta_initialized = False
