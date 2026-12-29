"""Provisional two-view motion gate. No contact or shot classification."""


class MotionGate:
    def __init__(self, threshold=1.5):
        self.threshold = threshold
        self.reset()

    def reset(self):
        self.last = self.quiet = self.start = self.active = None
        self.armed = False

    def step(self, t, face, line):
        if self.last is not None and not 0 < t-self.last <= .25:
            self.reset()
        self.last = t
        moving = min(face, line) >= self.threshold
        if not self.armed:
            if moving:
                self.quiet = None
            elif self.quiet is None:
                self.quiet = t
            elif t-self.quiet >= 1:
                self.armed = True
            return False
        if moving:
            if self.start is None:
                self.start = t
            self.active = t
            if t-self.start > 4:
                self.reset()
        elif self.start is not None:
            if self.active-self.start < .15 and t-self.active > .15:
                self.start = self.active = None
            elif t-self.active >= .85:
                self.reset()
                return True
        return False
