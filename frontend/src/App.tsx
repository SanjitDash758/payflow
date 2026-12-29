import { createBrowserRouter, RouterProvider } from 'react-router'
import { AppShell } from '@/components/layout/AppShell'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { PlaceholderPage } from '@/pages/PlaceholderPage'
import { NAV_ITEMS } from '@/lib/navigation'

const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      ...NAV_ITEMS.map((item) => ({ path: item.path, element: <PlaceholderPage item={item} /> })),
      { path: '*', element: <NotFoundPage /> },
    ],
  },
])

export default function App() {
  return <RouterProvider router={router} />
}
