# Legacy Pokedex Screen Retirement & Migration — design spec
Source: `feature/pokedex/.../PokedexScreen.kt` and `PokedexDetailScreen.kt`
Target: [DELETED & REPLACED]
Date: 2026-08-28

## 1. Intent
- **Purpose:** Document the total retirement and architectural teardown of the legacy PokeAPI sample module (`:feature:pokedex`) and its replacement with the Mental Math Roadmap.
- **Root Cause:** `:feature:pokedex` was imported as starter-template boilerplate. Its inclusion creates severe domain confusion, introduces 18 off-token hardcoded color literals, and imports third-party image loading libraries (Landscapist Glide) unnecessary for mental math calculation.

## 2. Structural & Code Redundancies to Eliminate
1. **Screens & Composables to Delete:**
   - `feature/pokedex/.../presentation/list/PokedexScreen.kt` (165 lines)
   - `feature/pokedex/.../presentation/detail/PokedexDetailScreen.kt` (198 lines)
   - `feature/pokedex/.../presentation/list/components/PokemonCard.kt`
   - `feature/pokedex/.../presentation/list/components/PokemonGrid.kt`
   - `feature/pokedex/.../presentation/list/components/PokemonSearchBar.kt`
   - `feature/pokedex/.../presentation/list/components/PokedexHeader.kt`
   - `feature/pokedex/.../presentation/detail/components/PokemonDetailContent.kt`
   - `feature/pokedex/.../presentation/detail/components/PokemonStatRow.kt`
   - `feature/pokedex/.../presentation/detail/components/PokemonDetailCard.kt`
2. **Duplicated Design System Components to Delete:**
   - `CustomCircularProgressIndicator.kt` (replace with `core:designsystem:LoadingIndicator`)
   - `CustomLinearProgressIndicator.kt` (replace with `core:designsystem:AppLinearProgressBar`)
3. **MVI Contracts & ViewModels to Delete:**
   - `PokedexContract.kt`, `PokedexViewModel.kt`
   - `DetailContract.kt`, `DetailViewModel.kt`
4. **Navigation Route Deletions:**
   - Remove `Route.Pokedex` and `Route.PokedexDetail` from `Route.kt:11, 15`.

## 3. Token & Asset Cleanup
- **Colors Purged:** 18 hardcoded color literals in `PokemonDetailContent.kt:43-62` (`Color(0xFFFF5722)`, `Color(0xFF2196F3)`, `Color(0xFF4CAF50)`, etc.) completely removed.
- **Dependencies Purged:** Remove `com.github.skydoves:landscapist-glide` from `feature/pokedex/build.gradle.kts`.

## 4. Migration Destination
All functionality is superseded by `:feature:curriculum` as detailed in `design-spec-curriculum.md`.
