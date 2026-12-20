"""The ASGI application. Python Workers have no threads, so nothing here may start one."""

from collections.abc import Callable
from concurrent.futures import Executor, Future
from typing import Any

import django
from asgiref.sync import ThreadSensitiveContext
from django.core.handlers.asgi import ASGIHandler


class _InlineExecutor(Executor):
    """Runs the work where it is submitted."""

    def submit[**P, T](self, fn: Callable[P, T], /, *args: P.args, **kwargs: P.kwargs) -> Future[T]:
        future: Future[T] = Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except BaseException as error:
            future.set_exception(error)
        return future


class _ThreadFreeHandler(ASGIHandler):  # type: ignore[misc]
    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        async with ThreadSensitiveContext(executor=_InlineExecutor()):
            await self.handle(scope, receive, send)


django.setup(set_prefix=False)
application = _ThreadFreeHandler()
