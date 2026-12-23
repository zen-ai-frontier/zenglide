"""Top-anchored voice and text bar. Geometry is in physical work-area pixels."""


def dock(work_left,work_right,width,scale,center=None):
    if work_right-work_left<width:
        raise ValueError("Bar does not fit this display")
    gap = min(round(15*scale),(work_right-work_left-width)//2)
    options = (work_left+gap,(work_left+work_right-width)//2,work_right-gap-width)
    if center is None:
        return options[1]
    return min(options,key=lambda x:abs(x+width/2-center))


def submit(panel):
    """Enter in the bar. A running request takes the words as extra instructions."""
    app = panel.app
    text = panel.line.get().strip()
    if not text or app.active and not hasattr(app.turn,"hear"):
        return
    if not app.session.ready:
        app.connect()               # The words stay in the bar until there is somebody to read them.
        return
    panel.line.set("")
    panel.adding = False
    app.tell(text)
