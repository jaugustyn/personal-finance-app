"""Supported banks. See Bank in base.py to learn how to add one."""
from finance.banks.base import Bank
from finance.banks.credit_agricole import CreditAgricole
from finance.banks.revolut import Revolut

BANKS: tuple[Bank, ...] = (CreditAgricole(), Revolut())
