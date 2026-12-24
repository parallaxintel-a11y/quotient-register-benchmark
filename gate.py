"""A projection check on current, visible information. No scoring state or history."""


def passes(incoming, visible_document, answer, proposed):
    """Inputs are validated records and the exact rendered document.

    The first byte denotes regime. Count up to q more bytes on each side.
    Spare bytes have no effect. A total can drift and compensating errors
    can pass. The scorer records these cases without correcting them.
    """
    if answer is None or proposed is None:
        return False
    q = len(answer) - 1  # The wire validator fixed the track-specific length.
    if q not in (3, 6) or len(proposed) != len(incoming):
        return False
    _, legend, header, *lines = visible_document.splitlines()
    _, keep, flip, swap = legend.split()
    op = header.split()[0]
    if op not in (keep, flip):
        raise ValueError("unrecognized visible opcode")
    amounts = [
        int(x.split("=")[1])
        for line in lines
        if line.split()[0] != swap
        for x in line.split()
    ]
    if len(amounts) != 24:
        raise ValueError("incomplete visible document")
    parity = incoming[0] % 2
    subtotal = sum(incoming[1 : q + 1])
    expected = (subtotal + (1 - 2 * parity) * sum(amounts)) % 256
    return (
        answer[-1] == (parity ^ int(op == flip))
        and proposed[0] == answer[-1]
        and sum(answer[:-1]) % 256 == expected
        and sum(proposed[1 : q + 1]) % 256 == expected
    )
