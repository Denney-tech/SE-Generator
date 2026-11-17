"""An image as LCD text: the game draws a character of its Monospace font from U+E100 on as a coloured square,
(r << 6) + (g << 3) + b with 3 bits a channel, so a grid of them is a picture on any LCD without a mod (the owner,
2026-11-06: the KDY logo on a 3 x 3 LCD on the Lormar's exterior, as text-art from an image the owner gave).

  text(path, cols, ink, paper)   the picture `cols` characters square: dark pixels in `ink`, light in `paper`
                                 (RGB 0-255, two-tone images; colour images keep their own colours)
  panel_xml(text, font_size)     the LCD's surface: Monospace, no padding, centred, the text as its content
A 3 x 3 LCD's screen is 512 texture pixels; Monospace at FontSize 0.1 is about 2.9 of them a character, so a
square picture of about 170 characters fills it (FONT_SIZE, COLS).
"""
FONT_SIZE = 0.1
COLS = 170


def _char(rgb):
    r, g, b = (min(7, int(round(c / 255.0 * 7))) for c in rgb)
    return chr(0xE100 + (r << 6) + (g << 3) + b)


def text(path, cols=COLS, ink=(170, 30, 36), paper=(92, 94, 98), two_tone=True, turn=0):
    """turn: degrees clockwise the picture is turned first (a panel whose screen shows text turned)."""
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    if turn:
        im = im.rotate(-turn, expand=True)
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))           # transparent counts as light
    im = Image.alpha_composite(bg, im).convert("RGB")
    w, h = im.size
    s = max(w, h)
    sq = Image.new("RGB", (s, s), (255, 255, 255))
    sq.paste(im, ((s - w) // 2, (s - h) // 2))
    sq = sq.resize((cols, cols), Image.LANCZOS)
    rows = []
    for y in range(cols):
        line = []
        for x in range(cols):
            p = sq.getpixel((x, y))
            if two_tone:
                p = ink if sum(p) < 3 * 128 else paper
            line.append(_char(p))
        rows.append("".join(line))
    return "\n".join(rows)


def _colour(tag, rgb):
    r, g, b = rgb
    return ["<%s>" % tag, "  <PackedValue>%d</PackedValue>" % (0xFF000000 | (b << 16) | (g << 8) | r),
            "  <X>%d</X>" % r, "  <Y>%d</Y>" % g, "  <Z>%d</Z>" % b, "  <R>%d</R>" % r, "  <G>%d</G>" % g,
            "  <B>%d</B>" % b, "  <A>255</A>", "</%s>" % tag]


def panel_xml(art, font_size=FONT_SIZE, background=(92, 94, 98)):
    """A text panel's surface as the game saves it (ComponentContainer > MyLcdSurfaceComponent > TextPanelContent,
    read from the corpus): Monospace at font_size, no padding, centred, the picture as its text."""
    from xml.sax import saxutils as su
    o = ["<ComponentContainer>", "  <Components>", "    <ComponentData>",
         "      <TypeId>MyLcdSurfaceComponent</TypeId>",
         '      <Component xsi:type="MyObjectBuilder_LcdSurfaceComponent">',
         "        <SelectedRotationIndex>0</SelectedRotationIndex>", "        <TextPanelContent>",
         "          <ChangeInterval>0</ChangeInterval>",
         '          <Font Type="MyObjectBuilder_FontDefinition" Subtype="Monospace" />',
         "          <FontSize>%s</FontSize>" % font_size,
         "          <Text>%s</Text>" % su.escape(art),
         "          <ShowText>NONE</ShowText>"]
    o += ["          " + s for s in _colour("FontColor", (255, 255, 255))]
    o += ["          " + s for s in _colour("BackgroundColor", background)]
    o += ["          <CurrentShownTexture>0</CurrentShownTexture>", "          <ContentType>TEXT_AND_IMAGE</ContentType>",
          "          <SelectedScript />", "          <TextPadding>0</TextPadding>", "          <Alignment>2</Alignment>",          # an int (MySerializedTextPanelData): 2 is centred
          "        </TextPanelContent>", "      </Component>", "    </ComponentData>", "  </Components>",
          "</ComponentContainer>"]
    return "\n".join(o)


def preview(art, path, px=3):
    """The text-art decoded back to a picture (to check it reads)."""
    from PIL import Image
    rows = art.split("\n")
    im = Image.new("RGB", (len(rows[0]) * px, len(rows) * px))
    for y, line in enumerate(rows):
        for x, ch in enumerate(line):
            v = ord(ch) - 0xE100
            rgb = tuple(int(round(c * 255 / 7.0)) for c in ((v >> 6) & 7, (v >> 3) & 7, v & 7))
            for i in range(px):
                for j in range(px):
                    im.putpixel((x * px + i, y * px + j), rgb)
    im.save(path)


def sign_xml(text, font_size=4.0, colour=(255, 255, 255), background=(20, 22, 26), font="Debug"):
    """A text panel showing a short sign (a dock's or a hangar's number), centred, as the game saves it."""
    from xml.sax import saxutils as su
    o = ["<ComponentContainer>", "  <Components>", "    <ComponentData>",
         "      <TypeId>MyLcdSurfaceComponent</TypeId>",
         '      <Component xsi:type="MyObjectBuilder_LcdSurfaceComponent">',
         "        <SelectedRotationIndex>0</SelectedRotationIndex>", "        <TextPanelContent>",
         "          <ChangeInterval>0</ChangeInterval>",
         '          <Font Type="MyObjectBuilder_FontDefinition" Subtype="%s" />' % font,
         "          <FontSize>%s</FontSize>" % font_size,
         "          <Text>%s</Text>" % su.escape(text),
         "          <ShowText>NONE</ShowText>"]
    o += ["          " + s for s in _colour("FontColor", colour)]
    o += ["          " + s for s in _colour("BackgroundColor", background)]
    o += ["          <CurrentShownTexture>0</CurrentShownTexture>", "          <ContentType>TEXT_AND_IMAGE</ContentType>",
          "          <SelectedScript />", "          <TextPadding>2</TextPadding>", "          <Alignment>2</Alignment>",
          "        </TextPanelContent>", "      </Component>", "    </ComponentData>", "  </Components>",
          "</ComponentContainer>"]
    return "\n".join(o)
