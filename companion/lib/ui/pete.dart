import 'package:flutter_svg/flutter_svg.dart';
import 'package:material_ui/material_ui.dart';

/// Pete's face, which says what Pete is doing rather than decorating it
/// (roadmaps/pete.md, the mood table).
enum PeteMood {
  /// At rest; the default.
  happy,

  /// A reply is streaming, a brief is being written.
  thinking,

  /// A goal met, a streak kept.
  joy,

  /// Something went wrong, or is slipping.
  worried,

  /// Out of budget, a rest day, a nudge to stop.
  sleepy;

  /// The mood the API names (a nudge's `mood`), or [happy] when it names
  /// none this build draws.
  static PeteMood fromName(String? name) => values.asNameMap()[name] ?? happy;
}

/// How much of Pete is drawn: the whole figure, or the head alone on a
/// square, which is the speaker mark beside a reply and reads down to 20 px.
enum PeteCrop { figure, avatar }

/// Pete, drawn from `assets/pete/` (written by `scripts/gen_pete.py`), fitted
/// into a square of [size].
///
/// The drawing keeps its own colours in both hours: its cream sticker
/// outline is what makes the navy rim read on the dusk sky, so it is never
/// given a colour filter or a theme colour.
///
/// Decorative unless [semanticLabel] is given: beside a reply, the reply is
/// what a screen reader should read.
class Pete extends StatelessWidget {
  final PeteMood mood;
  final PeteCrop crop;
  final double size;
  final String? semanticLabel;

  const Pete({
    super.key,
    this.mood = PeteMood.happy,
    this.crop = PeteCrop.avatar,
    this.size = 32,
    this.semanticLabel,
  });

  /// The asset for [mood] in [crop], as the generator names it.
  static String asset(PeteMood mood, PeteCrop crop) => switch (crop) {
        PeteCrop.figure => 'assets/pete/pete-${mood.name}.svg',
        PeteCrop.avatar => 'assets/pete/avatar-${mood.name}.svg',
      };

  /// The avatar for [mood] as a 256 px PNG, rasterized by
  /// `scripts/gen_icons.py` for what takes no SVG: a notification's picture.
  static String avatarPng(PeteMood mood) => 'assets/pete/avatar-${mood.name}.png';

  // The square box holds the layout still while the drawing decodes, and
  // keeps the figure, a little taller than wide, on the same footprint.
  @override
  Widget build(BuildContext context) => SizedBox.square(
        dimension: size,
        child: SvgPicture.asset(
          asset(mood, crop),
          width: size,
          height: size,
          semanticsLabel: semanticLabel,
          excludeFromSemantics: semanticLabel == null,
        ),
      );
}
