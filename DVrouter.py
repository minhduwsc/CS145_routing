####################################################
# DVrouter.py
# Name: Nguyen Minh Duc
# HUID: 24020448
#####################################################

import json

from packet import Packet
from router import Router


class DVrouter(Router):
    """Distance vector routing protocol implementation.

    Add your own class fields and initialization code (e.g. to create forwarding table
    data structures). See the `Router` base class for docstrings of the methods to
    override.
    """

    def __init__(self, addr, heartbeat_time):
        Router.__init__(self, addr)  # Initialize base class - DO NOT REMOVE
        self.heartbeat_time = heartbeat_time
        self.last_time = 0

        self.INFINITY = 16
        self.neighbors = {}         # port -> (neighbor_addr, cost)
        self.neighbor_dvs = {}      # port -> {dst: cost}
        self.dv = {self.addr: 0}    # distance vector của chính router này
        self.forwarding_table = {}  # dst -> port

    def broadcast(self):
        """Gửi distance vector của router này cho mọi hàng xóm."""
        for port, (neighbor, cost) in self.neighbors.items():
            vec = {}
            for dst, d in self.dv.items():
                # Poisoned reverse: nếu đường đến dst đi qua chính hàng xóm này
                # (kể cả qua link song song khác) thì báo là "không tới được".
                best_port = self.forwarding_table.get(dst)
                best_nbr = self.neighbors.get(best_port, (None, None))[0]
                if best_nbr == neighbor and dst != neighbor:
                    vec[dst] = self.INFINITY
                else:
                    vec[dst] = d
            p = Packet(Packet.ROUTING, self.addr, neighbor, json.dumps(vec))
            self.send(port, p)

    def recompute(self):
        """Tính lại distance vector và bảng chuyển tiếp (Bellman-Ford).

        Trả về True nếu có gì thay đổi (cần broadcast lại).
        """
        new_dv = {self.addr: 0}
        new_ft = {}

        for port, (neighbor, cost) in sorted(self.neighbors.items()):
            # Ứng viên 1: đi thẳng tới hàng xóm
            candidates = {neighbor: cost}
            # Ứng viên 2: đi qua hàng xóm tới các đích mà nó báo
            for dst, d in self.neighbor_dvs.get(port, {}).items():
                if dst == self.addr:
                    continue
                total = cost + d
                if dst not in candidates or total < candidates[dst]:
                    candidates[dst] = total

            for dst, total in candidates.items():
                if total >= self.INFINITY:
                    continue  # coi như không tới được
                if dst not in new_dv or total < new_dv[dst]:
                    new_dv[dst] = total
                    new_ft[dst] = port

        changed = (new_dv != self.dv) or (new_ft != self.forwarding_table)
        self.dv = new_dv
        self.forwarding_table = new_ft
        return changed

    def handle_packet(self, port, packet):
        """Process incoming packet."""
        if packet.is_traceroute:
            # Gói dữ liệu thường: chuyển tiếp theo bảng chuyển tiếp
            out_port = self.forwarding_table.get(packet.dst_addr)
            if out_port is not None:
                self.send(out_port, packet)
        else:
            # Gói định tuyến: chứa distance vector của hàng xóm
            if port not in self.neighbors:
                return
            neighbor = self.neighbors[port][0]
            if packet.src_addr != neighbor:
                return
            received = json.loads(packet.content)
            if received != self.neighbor_dvs.get(port):
                self.neighbor_dvs[port] = received
                if self.recompute():
                    self.broadcast()

    def handle_new_link(self, port, endpoint, cost):
        """Handle new link."""
        if port in self.neighbors and self.neighbors[port][0] != endpoint:
            self.neighbor_dvs.pop(port, None)
        self.neighbors[port] = (endpoint, cost)
        self.recompute()
        # Luôn broadcast để hàng xóm mới biết vector của mình
        self.broadcast()

    def handle_remove_link(self, port):
        """Handle removed link."""
        if port not in self.neighbors:
            return
        del self.neighbors[port]
        self.neighbor_dvs.pop(port, None)
        if self.recompute():
            self.broadcast()

    def handle_time(self, time_ms):
        """Handle current time."""
        if time_ms - self.last_time >= self.heartbeat_time:
            self.last_time = time_ms
            self.broadcast()

    def __repr__(self):
        """Representation for debugging in the network visualizer."""
        return (
            f"DVrouter(addr={self.addr})\n"
            f"dv={self.dv}\n"
            f"ft={self.forwarding_table}"
        )

