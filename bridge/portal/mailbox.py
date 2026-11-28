"""Only the deployment computer can advertise itself as the relay."""
from ..center.mailbox import Mailbox
from .security import device_role


class PortalMailbox(Mailbox):
    def __init__(self, root, host_id):
        super().__init__(root)
        self.host_id = host_id

    def records(self, group):
        records = super().records(group)
        if group == "devices":
            return [r for r in records if isinstance(r, dict) and r.get("role") == device_role(r.get("id"), self.host_id)]
        return records

    def put_record(self, group, key, data):
        if group == "devices" and data.get("role") != device_role(key, self.host_id):
            raise ValueError("设备身份与当前角色不一致，请更新并重启这台电脑的服务")
        super().put_record(group, key, data)
