"""SP-A 공통 예외 계층 (스펙 §7, 2차 요구사항 §20).

오류 코드는 클래스명에서 자동 파생한다: CaptchaRequiredError -> CAPTCHA_REQUIRED.
user_actionable=True는 사용자가 브라우저에서 직접 조치하여 복구할 수 있음을 뜻한다.
"""

import re


class SunoBrowserError(Exception):
    user_actionable = False

    @property
    def code(self) -> str:
        name = type(self).__name__.removesuffix("Error")
        return re.sub(r"(?<!^)(?=[A-Z])", "_", name).upper()


class ConfigurationError(SunoBrowserError):
    pass


class BrowserLaunchError(SunoBrowserError):
    pass


class BrowserProfileLockedError(SunoBrowserError):
    pass


class NavigationError(SunoBrowserError):
    pass


class LoginRequiredError(SunoBrowserError):
    user_actionable = True


class CaptchaRequiredError(SunoBrowserError):
    user_actionable = True


class UserApprovalRequiredError(SunoBrowserError):
    user_actionable = True


class LocatorNotFoundError(SunoBrowserError):
    pass


class LocatorAmbiguousError(SunoBrowserError):
    pass


class UnsupportedCapabilityError(SunoBrowserError):
    pass


class InputValidationError(SunoBrowserError):
    pass


class SubmitStateUnknownError(SunoBrowserError):
    user_actionable = True


class GenerationTimeoutError(SunoBrowserError):
    pass


class ResultDetectionError(SunoBrowserError):
    pass


class DownloadError(SunoBrowserError):
    pass


class CredentialStoreError(SunoBrowserError):
    pass


class PersistenceError(SunoBrowserError):
    pass


class InvalidStateTransitionError(SunoBrowserError):
    pass


class JobNotFoundError(SunoBrowserError):
    pass
