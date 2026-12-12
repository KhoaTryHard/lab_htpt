"""Chon cong trong cho cac kiem thu tien trinh node."""

from dht_lab.demo import choose_base_port


def free_ports(count):
    return choose_base_port(count, preferred=0)
