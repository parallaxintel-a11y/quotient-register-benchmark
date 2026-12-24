"""A projection check on current, visible information. No scoring state or history."""


def passes(incoming, visible_document, answer, proposed):
    """Inputs are validated records and the exact rendered document.

    The first carry byte denotes regime. Remaining bytes have the same
    modular total as the represented pools. A total can drift and a
    compensating pair of errors can pass. Neither outcome is corrected here.
    """
    if answer is None or proposed is None:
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
    expected = (sum(incoming[1:]) + (1 - 2 * parity) * sum(amounts)) % 256
    return (
        answer[-1] == (parity ^ int(op == flip))
        and proposed[0] == answer[-1]
        and sum(answer[:-1]) % 256 == expected
        and sum(proposed[1:]) % 256 == expected
    )
