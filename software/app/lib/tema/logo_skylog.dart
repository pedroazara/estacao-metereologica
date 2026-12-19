import 'package:flutter/material.dart';

import 'tema_skylog.dart';

/// Geometria do SVG oficial; sem dependência de rede ou sombra.
class LogoSkyLog extends StatelessWidget {
  const LogoSkyLog({super.key});

  @override
  Widget build(BuildContext context) {
    final escuro = Theme.of(context).brightness == Brightness.dark;
    return Semantics(
      label: 'SkyLog',
      image: true,
      child: ExcludeSemantics(
        child: Padding(
          padding: const EdgeInsets.all(18),
          child: SizedBox(
            width: 176,
            height: 60,
            child: Stack(
              children: [
                Positioned(
                  left: 0,
                  top: 0,
                  child: CustomPaint(
                    size: const Size(50, 60),
                    painter: _Simbolo(escuro),
                  ),
                ),
                Positioned(
                  left: 52,
                  top: 0,
                  child: Baseline(
                    baseline: 42,
                    baselineType: TextBaseline.alphabetic,
                    child: Text(
                      'SkyLog',
                      textScaler: TextScaler.noScaling,
                      style: TextStyle(
                        fontFamily: 'SpaceMono',
                        fontSize: 30,
                        fontWeight: FontWeight.w700,
                        color: escuro ? Colors.white : CoresSkyLog.azulProfundo,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _Simbolo extends CustomPainter {
  final bool escuro;
  const _Simbolo(this.escuro);

  @override
  void paint(Canvas canvas, Size size) {
    final trajeto = Path()
      ..moveTo(14, 43)
      ..cubicTo(20, 47, 34, 45, 34, 37)
      ..cubicTo(34, 28, 12, 28, 13, 20)
      ..cubicTo(14, 12, 30, 9, 37, 15);
    final tinta = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 5
      ..strokeCap = StrokeCap.round
      ..shader = LinearGradient(
        begin: const Alignment(-0.52, 0.5),
        end: const Alignment(0.36, -0.5333333333),
        colors: [
          escuro ? CoresSkyLog.azulClaro : CoresSkyLog.azulProfundo,
          CoresSkyLog.amareloSol,
        ],
      ).createShader(const Rect.fromLTWH(0, 0, 50, 60));
    canvas.drawPath(trajeto, tinta);
    canvas.drawCircle(const Offset(13, 43), 3.5, Paint()..color = Colors.white);
    canvas.drawCircle(
      const Offset(13, 43),
      3.5,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.5
        ..color = escuro ? CoresSkyLog.azulGelo : CoresSkyLog.azulProfundo,
    );
    canvas.drawCircle(
      const Offset(37, 15),
      4.5,
      Paint()..color = CoresSkyLog.amareloSol,
    );
  }

  @override
  bool shouldRepaint(_Simbolo oldDelegate) => oldDelegate.escuro != escuro;
}
