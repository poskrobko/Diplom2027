import { Suspense } from 'react';
import {
  Avatar,
  Box,
  Burger,
  Button,
  Center,
  Container,
  Divider,
  Drawer,
  Group,
  Loader,
  Menu,
  Stack,
  Text,
  UnstyledButton,
} from '@mantine/core';
import { useDisclosure } from '@mantine/hooks';
import {
  IconBooks,
  IconChevronDown,
  IconHistory,
  IconLogin,
  IconLogout,
  IconMap2,
  IconAdjustmentsHorizontal,
  IconBookmarks,
  IconSettings,
  IconUserPlus,
  IconCompass,
  type Icon,
} from '@tabler/icons-react';
import { Link, NavLink, Outlet, ScrollRestoration, useNavigate } from 'react-router';
import type { Role } from '../api/types';
import { useAuth } from '../auth/AuthContext';
import { ROLE_LABELS } from '../auth/roles';
import { useAppConfig } from '../config/ConfigContext';
import { FEATURE_MODULES } from '../features/registry';

interface NavItem {
  label: string;
  to: string;
  role: Role | null;
  icon: Icon | React.ComponentType<{ size?: number; stroke?: number }>;
}

const BASE_NAV: NavItem[] = [
  { label: 'Каталог', to: '/catalog', role: null, icon: IconMap2 },
  { label: 'Подобрать поездку', to: '/preferences', role: null, icon: IconAdjustmentsHorizontal },
  { label: 'Мои подборки', to: '/selections', role: 'tourist', icon: IconBookmarks },
  { label: 'База знаний', to: '/kb', role: 'expert', icon: IconBooks },
  { label: 'Администрирование', to: '/admin', role: 'admin', icon: IconSettings },
];

export function Logo() {
  return (
    <Group gap={10} wrap="nowrap">
      <Center
        w={38}
        h={38}
        style={{ borderRadius: 12, background: 'var(--c-primary)', color: 'var(--c-ink)', flexShrink: 0 }}
        aria-hidden
      >
        <IconCompass size={24} stroke={2} />
      </Center>
      <span className="logo-text">ТурПодбор</span>
    </Group>
  );
}

function useNavItems(): NavItem[] {
  const { user, hasRole } = useAuth();
  const { isEnabled } = useAppConfig();
  const featureItems: NavItem[] = FEATURE_MODULES.filter((m) => isEnabled(m.flag)).flatMap((m) =>
    (m.nav ?? [])
      .filter((n) => (n.placement ?? 'header') === 'header')
      .map((n) => ({ label: n.label, to: n.to, role: n.role, icon: n.icon ?? IconCompass })),
  );
  return [...BASE_NAV, ...featureItems].filter((item) => item.role === null || (user && hasRole(item.role)));
}

function UserMenu() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  if (!user) return null;
  const initials = user.full_name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join('');
  return (
    <Menu position="bottom-end" width={240} shadow="md">
      <Menu.Target>
        <UnstyledButton aria-label="Меню пользователя">
          <Group gap={8} wrap="nowrap">
            <Avatar radius="xl" size={36} color="amber" variant="filled">
              {initials || '?'}
            </Avatar>
            <Box visibleFrom="sm" style={{ lineHeight: 1.2 }}>
              <Text fw={700} fz="sm" lineClamp={1} maw={160}>
                {user.full_name}
              </Text>
              <Text fz="xs" c="dimmed">
                {ROLE_LABELS[user.role]}
              </Text>
            </Box>
            <IconChevronDown size={16} />
          </Group>
        </UnstyledButton>
      </Menu.Target>
      <Menu.Dropdown>
        <Menu.Label>
          {user.full_name} · {ROLE_LABELS[user.role]}
        </Menu.Label>
        <Menu.Item leftSection={<IconAdjustmentsHorizontal size={16} />} component={Link} to="/preferences">
          Мои предпочтения
        </Menu.Item>
        <Menu.Item leftSection={<IconHistory size={16} />} component={Link} to="/results">
          История подборов
        </Menu.Item>
        <Menu.Item leftSection={<IconBookmarks size={16} />} component={Link} to="/selections">
          Мои подборки
        </Menu.Item>
        <Menu.Divider />
        <Menu.Item
          color="red"
          leftSection={<IconLogout size={16} />}
          onClick={() => {
            void logout().then(() => navigate('/'));
          }}
        >
          Выйти
        </Menu.Item>
      </Menu.Dropdown>
    </Menu>
  );
}

function GuestButtons({ vertical = false, onClick }: { vertical?: boolean; onClick?: () => void }) {
  const Wrapper = vertical ? Stack : Group;
  return (
    <Wrapper gap="xs">
      <Button component={Link} to="/login" variant="subtle" leftSection={<IconLogin size={18} />} onClick={onClick}>
        Войти
      </Button>
      <Button component={Link} to="/register" leftSection={<IconUserPlus size={18} />} onClick={onClick}>
        Регистрация
      </Button>
    </Wrapper>
  );
}

function Header() {
  const [opened, { toggle, close }] = useDisclosure(false);
  const { user, initializing } = useAuth();
  const items = useNavItems();

  return (
    <Box
      component="header"
      style={{
        position: 'sticky',
        top: 0,
        zIndex: 100,
        background: 'rgba(255, 251, 242, 0.94)',
        backdropFilter: 'blur(8px)',
        borderBottom: '1px solid var(--c-border)',
      }}
    >
      <Container size="xl" h={68}>
        <Group h="100%" justify="space-between" wrap="nowrap" gap="sm">
          <Group gap="lg" wrap="nowrap">
            <Link to="/" style={{ textDecoration: 'none' }} aria-label="ТурПодбор — на главную">
              <Logo />
            </Link>
            <Group gap={2} visibleFrom="md" component="nav" aria-label="Основная навигация" wrap="nowrap">
              {items.map((item) => (
                <NavLink key={item.to} to={item.to} className="nav-link">
                  <item.icon size={18} stroke={1.8} />
                  {item.label}
                </NavLink>
              ))}
            </Group>
          </Group>
          <Group gap="sm" wrap="nowrap">
            {!initializing && (user ? <UserMenu /> : <Box visibleFrom="sm"><GuestButtons /></Box>)}
            <Burger opened={opened} onClick={toggle} hiddenFrom="md" aria-label="Открыть меню" />
          </Group>
        </Group>
      </Container>
      <Drawer opened={opened} onClose={close} title={<Logo />} size="xs" hiddenFrom="md" position="right">
        <Stack gap={4} component="nav" aria-label="Меню">
          {items.map((item) => (
            <NavLink key={item.to} to={item.to} className="nav-link" onClick={close}>
              <item.icon size={20} stroke={1.8} />
              {item.label}
            </NavLink>
          ))}
          {!user && (
            <>
              <Divider my="sm" />
              <GuestButtons vertical onClick={close} />
            </>
          )}
        </Stack>
      </Drawer>
    </Box>
  );
}

function Footer() {
  const { config } = useAppConfig();
  return (
    <Box component="footer" mt={64} py="lg" style={{ borderTop: '1px solid var(--c-border)' }}>
      <Container size="xl">
        <Group justify="space-between" gap="xs">
          <Text fz="sm" c="dimmed">
            ТурПодбор — поддержка принятия решений при выборе туристического продукта
          </Text>
          <Text fz="sm" c="dimmed">
            Редакция: {config.edition === 'diploma' ? 'дипломная' : 'курсовая'} · Бронирования и оплаты в системе нет
          </Text>
        </Group>
      </Container>
    </Box>
  );
}

export function Layout() {
  return (
    <Box mih="100vh" style={{ display: 'flex', flexDirection: 'column' }}>
      <Header />
      <Container size="xl" w="100%" pt="xl" px={{ base: 'md', sm: 'lg' }} style={{ flex: 1 }} component="main">
        <Suspense
          fallback={
            <Center py={80}>
              <Loader />
            </Center>
          }
        >
          <Outlet />
        </Suspense>
      </Container>
      <Footer />
      <ScrollRestoration />
    </Box>
  );
}
