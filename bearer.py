"""Fixed lab profiles for the video packetizer and receiver."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Bearer:
    mode: int
    audio: int
    slots: int
    frame_ticks: int
    blocks: int
    guard: int

    @property
    def budget(self):
        return self.slots*(self.blocks-self.guard)

    @property
    def stream_bytes(self):
        return self.slots*124

PROFILES = {
    'e': Bearer(4,290,10,9000,20,2),
    'e4': Bearer(4,249,4,9000,20,2),
    'a': Bearer(0,765,16,36000,5,1),
    'b': Bearer(1,657,12,36000,5,1),
}
