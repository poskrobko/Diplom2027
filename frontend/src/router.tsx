import { lazy, type ComponentType } from 'react';
import { createBrowserRouter } from 'react-router';
import { GuestOnly, RequireRole } from './auth/RequireRole';
import { featureRoutes } from './features/registry';
import { Layout } from './layout/Layout';
import { NotFoundPage } from './pages/NotFoundPage';
import { RouteErrorPage } from './pages/RouteErrorPage';

// Страницы загружаются по требованию — графики и формы не попадают в стартовый бандл.
function page<K extends string>(loader: () => Promise<Record<K, ComponentType>>, name: K) {
  return lazy(() => loader().then((m) => ({ default: m[name] })));
}

const HomePage = page(() => import('./pages/HomePage'), 'HomePage');
const LoginPage = page(() => import('./pages/auth/LoginPage'), 'LoginPage');
const RegisterPage = page(() => import('./pages/auth/RegisterPage'), 'RegisterPage');
const CatalogPage = page(() => import('./pages/catalog/CatalogPage'), 'CatalogPage');
const CountryPage = page(() => import('./pages/catalog/CountryPage'), 'CountryPage');
const CityPage = page(() => import('./pages/catalog/CityPage'), 'CityPage');
const PreferencesPage = page(() => import('./pages/preferences/PreferencesPage'), 'PreferencesPage');
const ResultsPage = page(() => import('./pages/results/ResultsPage'), 'ResultsPage');
const HistoryPage = page(() => import('./pages/results/HistoryPage'), 'HistoryPage');
const CityPickPage = page(() => import('./pages/results/CityPickPage'), 'CityPickPage');
const SelectionsPage = page(() => import('./pages/selections/SelectionsPage'), 'SelectionsPage');
const SelectionPage = page(() => import('./pages/selections/SelectionPage'), 'SelectionPage');
const KbPage = page(() => import('./pages/kb/KbPage'), 'KbPage');
const AdminPage = page(() => import('./pages/admin/AdminPage'), 'AdminPage');

export const router = createBrowserRouter([
  {
    path: '/',
    element: <Layout />,
    errorElement: <RouteErrorPage />,
    children: [
      { index: true, element: <HomePage /> },
      { path: 'login', element: <GuestOnly><LoginPage /></GuestOnly> },
      { path: 'register', element: <GuestOnly><RegisterPage /></GuestOnly> },
      { path: 'catalog', element: <CatalogPage /> },
      { path: 'catalog/countries/:id', element: <CountryPage /> },
      { path: 'catalog/cities/:id', element: <CityPage /> },
      { path: 'preferences', element: <RequireRole role="tourist"><PreferencesPage /></RequireRole> },
      { path: 'results', element: <RequireRole role="tourist"><HistoryPage /></RequireRole> },
      { path: 'results/:runId', element: <RequireRole role="tourist"><ResultsPage /></RequireRole> },
      { path: 'results/:runId/cities/:cityId', element: <RequireRole role="tourist"><CityPickPage /></RequireRole> },
      { path: 'selections', element: <RequireRole role="tourist"><SelectionsPage /></RequireRole> },
      { path: 'selections/:id', element: <RequireRole role="tourist"><SelectionPage /></RequireRole> },
      { path: 'kb', element: <RequireRole role="expert"><KbPage /></RequireRole> },
      { path: 'admin', element: <RequireRole role="admin"><AdminPage /></RequireRole> },
      // Дипломные разделы (подключаются по флагам из /api/config).
      ...featureRoutes(),
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]);
