####################################################
# LSrouter.py
# Name: Nguyen Minh Duc
# HUID: 24020448
#####################################################

import heapq
import json

from packet import Packet
from router import Router


class LSrouter(Router):
    """Link state routing protocol implementation.

    Add your own class fields and initialization code (e.g. to create forwarding table
    data structures). See the `Router` base class for docstrings of the methods to
    override.
    """

    def __init__(self, addr, heartbeat_time):
        Router.__init__(self, addr)  # Initialize base class - DO NOT REMOVE
        self.heartbeat_time = heartbeat_time
        self.last_time = 0

        self.neighbors = {}         # port -> (neighbor_addr, cost)
        self.seq = 0                # sequence number của link state của chính mình
        self.lsdb = {self.addr: (0, {})}  # origin -> (seq, {neighbor: cost})
        self.forwarding_table = {}  # dst -> port

    def make_lsp(self, origin, seq, links, dst_addr):
        """Tạo gói link state."""
        content = json.dumps({"origin": origin, "seq": seq, "links": links})
        return Packet(Packet.ROUTING, self.addr, dst_addr, content)

    def build_own_links(self):
        """Tạo map hàng xóm với chi phí nhỏ nhất (hỗ trợ link song song)."""
        links = {}
        for _port, (nbr, cost) in sorted(self.neighbors.items()):
            if nbr not in links or cost < links[nbr]:
                links[nbr] = cost
        return links

    def update_own_ls(self):
        """Tăng seq và cập nhật link state nếu liên kết của mình thay đổi."""
        links = self.build_own_links()
        if links != self.lsdb[self.addr][1]:
            self.seq += 1
            self.lsdb[self.addr] = (self.seq, links)
            return True
        return False

    def flood_own_ls(self):
        """Gửi link state hiện tại của mình cho mọi hàng xóm."""
        seq, links = self.lsdb[self.addr]
        for port, (nbr, _cost) in self.neighbors.items():
            self.send(port, self.make_lsp(self.addr, seq, links, nbr))

    def recompute(self):
        """Chạy Dijkstra trên lsdb để cập nhật bảng chuyển tiếp."""
        addr_port = {}
        addr_cost = {}
        for port, (nbr, cost) in sorted(self.neighbors.items()):
            if nbr not in addr_cost or cost < addr_cost[nbr]:
                addr_cost[nbr] = cost
                addr_port[nbr] = port

        graph = {origin: links for origin, (_s, links) in self.lsdb.items()}
        graph[self.addr] = addr_cost

        dist = {self.addr: 0}
        first_port = {}
        heap = [(0, self.addr)]
        while heap:
            d, u = heapq.heappop(heap)
            if d > dist.get(u, float("inf")):
                continue
            for v, c in graph.get(u, {}).items():
                nd = d + c
                if v not in dist or nd < dist[v]:
                    dist[v] = nd
                    if u == self.addr:
                        first_port[v] = addr_port[v]
                    else:
                        first_port[v] = first_port[u]
                    heapq.heappush(heap, (nd, v))

        self.forwarding_table = first_port

    def handle_packet(self, port, packet):
        """Process incoming packet."""
        if packet.is_traceroute:
            # Gói dữ liệu thường: chuyển tiếp theo bảng chuyển tiếp
            out_port = self.forwarding_table.get(packet.dst_addr)
            if out_port is not None:
                self.send(out_port, packet)
        else:
            # Gói link state của một router nào đó
            if port not in self.neighbors:
                return
            msg = json.loads(packet.content)
            origin = msg["origin"]
            seq = msg["seq"]
            links = msg["links"]

            if origin == self.addr:
                return  # link state của chính mình quay lại
            if origin in self.lsdb and seq <= self.lsdb[origin][0]:
                return  # tin cũ hoặc trùng, bỏ qua

            old_links = self.lsdb[origin][1] if origin in self.lsdb else None
            self.lsdb[origin] = (seq, links)
            if links != old_links:
                self.recompute()

            # Flood tiếp cho các hàng xóm khác (tránh gửi ngược về nguồn/cùng hàng xóm)
            in_nbr = self.neighbors[port][0]
            for p, (nbr, _cost) in self.neighbors.items():
                if p != port and nbr != in_nbr and nbr != origin:
                    self.send(p, self.make_lsp(origin, seq, links, nbr))

    def handle_new_link(self, port, endpoint, cost):
        """Handle new link."""
        self.neighbors[port] = (endpoint, cost)
        changed = self.update_own_ls()
        self.recompute()
        if changed:
            self.flood_own_ls()
        else:
            seq, links = self.lsdb[self.addr]
            self.send(port, self.make_lsp(self.addr, seq, links, endpoint))

        # Gửi cho hàng xóm mới toàn bộ lsdb mình đang có
        for origin, (seq, links) in self.lsdb.items():
            if origin != self.addr:
                self.send(port, self.make_lsp(origin, seq, links, endpoint))

    def handle_remove_link(self, port):
        """Handle removed link."""
        if port not in self.neighbors:
            return
        del self.neighbors[port]
        changed = self.update_own_ls()
        self.recompute()
        if changed:
            self.flood_own_ls()

    def handle_time(self, time_ms):
        """Handle current time."""
        if time_ms - self.last_time >= self.heartbeat_time:
            self.last_time = time_ms
            self.seq += 1
            links = self.build_own_links()
            self.lsdb[self.addr] = (self.seq, links)
            self.flood_own_ls()

    def __repr__(self):
        """Representation for debugging in the network visualizer."""
        return (
            f"LSrouter(addr={self.addr})\n"
            f"ft={self.forwarding_table}"
        )
