# Copyright: 2026, CCX Technologies

import asyncio
from functools import partial

from pyroute2 import IPRoute  # noqa pylint: disable=no-name-in-module, import-error
from pyroute2.netlink.exceptions import NetlinkError

# =================== from linux/can/netlink.h ==================

CAN_CTRLMODE_LISTENONLY = 0x02


class Canbus:

    NetlinkError = NetlinkError

    def __init__(self, loop=None, executor=None):
        self.loop = asyncio.get_event_loop() if loop is None else loop
        self.executor = executor
        self.ipr = IPRoute()
        self.lock = asyncio.Lock()

    def close(self):
        if not self.ipr.closed:
            self.ipr.close()

    def _get_info_data(self, device_id: int):
        try:
            links = self.ipr.get_links(device_id)
        except NetlinkError:
            return None

        try:
            linkinfo = links[0].get_attr('IFLA_LINKINFO')
        except IndexError:
            return None

        if not linkinfo or linkinfo.get_attr('IFLA_INFO_KIND') != 'can':
            return None

        return linkinfo.get_attr('IFLA_INFO_DATA')

    def _get_bitrate(self, device_id: int) -> int | None:
        info_data = self._get_info_data(device_id)
        if not info_data:
            return None

        bittiming = info_data.get_attr('IFLA_CAN_BITTIMING')
        return bittiming.get('bitrate') if bittiming else None

    def _get_listen_only(self, device_id: int) -> bool | None:
        info_data = self._get_info_data(device_id)
        if not info_data:
            return None

        ctrlmode = info_data.get_attr('IFLA_CAN_CTRLMODE')
        if not ctrlmode:
            return False

        return bool(ctrlmode.get('flags', 0) & CAN_CTRLMODE_LISTENONLY)

    def _set_bitrate(self, device_id: int, bitrate: int) -> None:
        try:
            self.ipr.link(
                    'set',
                    index=device_id,
                    kind='can',
                    can_bittiming={'bitrate': int(bitrate)},
            )
        except (OSError, NetlinkError) as exc:
            raise RuntimeError(
                    f"Failed to set {device_id} bitrate to {bitrate}: {exc}"
            ) from exc

    def _set_listen_only(self, device_id: int, enabled: bool) -> None:
        flags = CAN_CTRLMODE_LISTENONLY if enabled else 0
        try:
            self.ipr.link(
                    'set',
                    index=device_id,
                    kind='can',
                    can_ctrlmode={
                            'mask': CAN_CTRLMODE_LISTENONLY,
                            'flags': flags,
                    },
            )
        except (OSError, NetlinkError) as exc:
            raise RuntimeError(
                    f"Failed to set {device_id} listen-only to {enabled}: {exc}"
            ) from exc

    async def get_bitrate(self, device_id: int) -> int | None:
        if device_id <= 0:
            return None

        async with self.lock:
            return await self.loop.run_in_executor(
                    self.executor, partial(self._get_bitrate, device_id)
            )

    async def get_listen_only(self, device_id: int) -> bool | None:
        if device_id <= 0:
            return None

        async with self.lock:
            return await self.loop.run_in_executor(
                    self.executor, partial(self._get_listen_only, device_id)
            )

    async def set_bitrate(self, device_id: int, bitrate: int) -> None:
        if device_id <= 0 or bitrate <= 0:
            return

        async with self.lock:
            await self.loop.run_in_executor(
                    self.executor,
                    partial(self._set_bitrate, device_id, bitrate)
            )

    async def set_listen_only(self, device_id: int, enabled: bool) -> None:
        if device_id <= 0:
            return

        async with self.lock:
            await self.loop.run_in_executor(
                    self.executor,
                    partial(self._set_listen_only, device_id, enabled)
            )
