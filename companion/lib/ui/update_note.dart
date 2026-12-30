import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../brand.dart';
import '../services/app_updates.dart';
import '../theme/sky.dart';
import 'kit.dart';

/// "A new version of LifePete is ready": there when Google Play has one, and
/// nothing at all otherwise. It asks when it is first drawn and whenever the
/// app comes to the front ([AppUpdates.check] keeps that seldom).
class UpdateNote extends StatefulWidget {
  final AppUpdates updates;
  UpdateNote({super.key, AppUpdates? updates}) : updates = updates ?? AppUpdates.instance;

  @override
  State<UpdateNote> createState() => _UpdateNoteState();
}

class _UpdateNoteState extends State<UpdateNote> {
  late final AppLifecycleListener _lifecycle;

  @override
  void initState() {
    super.initState();
    _lifecycle = AppLifecycleListener(onResume: () => unawaited(widget.updates.check()));
    unawaited(widget.updates.check());
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    super.dispose();
  }

  Future<void> _update() async {
    final messenger = ScaffoldMessenger.of(context);
    if (await widget.updates.install()) return;
    messenger.hideCurrentSnackBar();
    messenger.showSnackBar(SnackBar(
      content: const Text('Couldn\'t update from here.'),
      duration: const Duration(seconds: 8),
      action: SnackBarAction(
        label: 'Open Google Play',
        onPressed: () => launchUrl(
          Uri.parse('https://play.google.com/store/apps/details?id=space.elghareeb.beats'),
          mode: LaunchMode.externalApplication,
        ),
      ),
    ));
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: widget.updates,
        builder: (context, _) {
          if (widget.updates.offered == null) return const SizedBox.shrink();
          final p = context.sky;
          return Padding(
            padding: const EdgeInsets.only(top: 18),
            child: Panel(
              radius: 20,
              padding: const EdgeInsets.fromLTRB(18, 14, 12, 10),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Semantics(
                  liveRegion: true,
                  child: Row(children: [
                    Icon(Icons.system_update_rounded, size: 20, color: p.leafInk),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text('A new version of $appName is ready.',
                          style: SkyType.body(14, weight: FontWeight.w700)),
                    ),
                  ]),
                ),
                const SizedBox(height: 10),
                Align(
                  alignment: Alignment.centerRight,
                  child: Wrap(spacing: 10, runSpacing: 8, children: [
                    SkyButton(label: 'Not now', onPressed: widget.updates.dismiss),
                    SkyButton(label: 'Update', kind: SkyButtonKind.dark, onPressed: _update),
                  ]),
                ),
              ]),
            ),
          );
        },
      );
}
