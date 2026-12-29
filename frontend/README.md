# PayFlow frontend

Engineering demonstration — no real payments or cardholder data are processed.

    npm install
    npm run dev      # development server
    npm run build    # type-check and production build

Status: foundation only (design system, navigation, shared components, data contracts).
All nine pages are placeholders. No backend calls are made.

| Path | Responsibility |
|---|---|
| src/lib/navigation.ts | The nine sections, their purpose and build phase |
| src/types/api.ts | Responses of the four existing API routes |
| src/types/domain.ts | Database record shapes (no read endpoints yet) |
| src/data/environment.ts | Data mode shown in the header, and the disclaimer |
| src/components/layout | Header, collapsible sidebar, mobile navigation |
| src/components/shared | Status badge, table, detail panel, metric card, states, technical panel, term tooltip |
| src/pages | Placeholder and not-found pages |

shadcn/ui and TanStack Query are not installed: nothing needs them yet.
A production host must serve index.html for unknown paths (client-side routing).
