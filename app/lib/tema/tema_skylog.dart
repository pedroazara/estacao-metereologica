import 'package:flutter/material.dart';

abstract final class CoresSkyLog {
  static const azulProfundo = Color(0xFF122B5C);
  static const amareloSol = Color(0xFFF7C948);
  static const azulMedio = Color(0xFF2E4E8C);
  static const azulClaro = Color(0xFF5C82C4);
  static const azulGelo = Color(0xFFC9D6EE);
  static const fundoClaro = Color(0xFFEEF1F6);
  static const fundoEscuro = Color(0xFF0B1730);
  static const cinzaTexto = Color(0xFF4A5568);
}

abstract final class TemaSkyLog {
  static final claro = _criar(Brightness.light);
  static final escuro = _criar(Brightness.dark);

  static ThemeData _criar(Brightness brilho) {
    final escuro = brilho == Brightness.dark;
    final cores =
        ColorScheme.fromSeed(
          seedColor: CoresSkyLog.azulProfundo,
          brightness: brilho,
        ).copyWith(
          primary: escuro ? CoresSkyLog.azulGelo : CoresSkyLog.azulProfundo,
          onPrimary: escuro ? CoresSkyLog.azulProfundo : Colors.white,
          primaryContainer: escuro
              ? CoresSkyLog.azulProfundo
              : const Color(0xFFE3EAF6),
          onPrimaryContainer: escuro ? Colors.white : CoresSkyLog.azulProfundo,
          secondary: CoresSkyLog.amareloSol,
          onSecondary: CoresSkyLog.azulProfundo,
          secondaryContainer: escuro
              ? const Color(0xFF453A20)
              : const Color(0xFFFFF4D3),
          onSecondaryContainer: escuro
              ? CoresSkyLog.amareloSol
              : CoresSkyLog.azulProfundo,
          tertiary: escuro ? CoresSkyLog.amareloSol : const Color(0xFF795900),
          onTertiary: escuro ? CoresSkyLog.azulProfundo : Colors.white,
          surface: escuro ? CoresSkyLog.fundoEscuro : Colors.white,
          onSurface: escuro ? Colors.white : CoresSkyLog.azulProfundo,
          onSurfaceVariant: escuro
              ? CoresSkyLog.azulGelo
              : CoresSkyLog.cinzaTexto,
          surfaceContainerLowest: escuro
              ? const Color(0xFF081225)
              : Colors.white,
          surfaceContainerLow: escuro
              ? const Color(0xFF10203B)
              : const Color(0xFFF7F9FC),
          surfaceContainer: escuro
              ? const Color(0xFF142642)
              : CoresSkyLog.fundoClaro,
          surfaceContainerHigh: escuro
              ? const Color(0xFF1B2E4D)
              : const Color(0xFFE3EAF6),
          surfaceContainerHighest: escuro
              ? const Color(0xFF253B5D)
              : const Color(0xFFDCE5F3),
          outline: escuro ? const Color(0xFF94A9CE) : const Color(0xFF65748B),
          outlineVariant: escuro
              ? const Color(0xFF2E4264)
              : const Color(0xFFD5DFEF),
          surfaceTint: Colors.transparent,
          inverseSurface: escuro
              ? CoresSkyLog.fundoClaro
              : CoresSkyLog.fundoEscuro,
          onInverseSurface: escuro ? CoresSkyLog.azulProfundo : Colors.white,
          inversePrimary: escuro
              ? CoresSkyLog.azulProfundo
              : CoresSkyLog.azulGelo,
        );
    final base = ThemeData(useMaterial3: true, colorScheme: cores);
    final forma = RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(12),
    );
    return base.copyWith(
      scaffoldBackgroundColor: escuro
          ? CoresSkyLog.fundoEscuro
          : CoresSkyLog.fundoClaro,
      textTheme: base.textTheme.copyWith(
        headlineMedium: base.textTheme.headlineMedium?.copyWith(
          fontSize: 28,
          fontWeight: FontWeight.w700,
        ),
        titleLarge: base.textTheme.titleLarge?.copyWith(
          fontSize: 21,
          fontWeight: FontWeight.w600,
        ),
        titleMedium: base.textTheme.titleMedium?.copyWith(
          fontWeight: FontWeight.w600,
        ),
      ),
      appBarTheme: AppBarTheme(
        backgroundColor: escuro
            ? CoresSkyLog.fundoEscuro
            : CoresSkyLog.fundoClaro,
        foregroundColor: cores.onSurface,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        centerTitle: false,
      ),
      cardTheme: CardThemeData(
        color: escuro ? cores.surfaceContainerLow : cores.surface,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        shape: forma.copyWith(side: BorderSide(color: cores.outlineVariant)),
        margin: const EdgeInsets.symmetric(vertical: 4),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: escuro ? cores.surfaceContainerLow : cores.surface,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        height: 76,
        indicatorColor: CoresSkyLog.amareloSol,
        iconTheme: WidgetStateProperty.resolveWith(
          (estados) => IconThemeData(
            color: estados.contains(WidgetState.selected)
                ? CoresSkyLog.azulProfundo
                : cores.onSurfaceVariant,
          ),
        ),
        labelTextStyle: WidgetStateProperty.resolveWith(
          (estados) => TextStyle(
            fontFamily: 'Roboto',
            fontSize: 12,
            fontWeight: estados.contains(WidgetState.selected)
                ? FontWeight.w700
                : FontWeight.w500,
            color: estados.contains(WidgetState.selected)
                ? cores.onSurface
                : cores.onSurfaceVariant,
          ),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          minimumSize: const Size(48, 48),
          shape: forma,
          textStyle: const TextStyle(
            fontFamily: 'Roboto',
            fontSize: 14,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          minimumSize: const Size(48, 48),
          shape: forma,
          side: BorderSide(color: cores.outlineVariant),
          textStyle: const TextStyle(
            fontFamily: 'Roboto',
            fontSize: 14,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: escuro ? cores.surfaceContainerLow : cores.surface,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: BorderSide(color: cores.outlineVariant),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(10),
          borderSide: BorderSide(color: cores.outlineVariant),
        ),
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 16,
          vertical: 14,
        ),
      ),
      chipTheme: base.chipTheme.copyWith(
        backgroundColor: cores.surface,
        selectedColor: cores.secondaryContainer,
        side: BorderSide(color: cores.outlineVariant),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
        labelStyle: TextStyle(
          fontFamily: 'Roboto',
          color: cores.onSurface,
          fontSize: 13,
        ),
      ),
      switchTheme: SwitchThemeData(
        thumbColor: WidgetStateProperty.resolveWith((estados) {
          if (estados.contains(WidgetState.disabled)) return null;
          return estados.contains(WidgetState.selected)
              ? CoresSkyLog.amareloSol
              : cores.outline;
        }),
        trackColor: WidgetStateProperty.resolveWith((estados) {
          if (estados.contains(WidgetState.disabled)) return null;
          return estados.contains(WidgetState.selected)
              ? CoresSkyLog.azulMedio
              : cores.surfaceContainerHighest;
        }),
      ),
      dividerTheme: DividerThemeData(color: cores.outlineVariant, thickness: 1),
      snackBarTheme: SnackBarThemeData(
        backgroundColor: cores.inverseSurface,
        contentTextStyle: TextStyle(
          fontFamily: 'Roboto',
          color: cores.onInverseSurface,
        ),
        actionTextColor: escuro
            ? CoresSkyLog.azulProfundo
            : CoresSkyLog.amareloSol,
      ),
    );
  }
}
