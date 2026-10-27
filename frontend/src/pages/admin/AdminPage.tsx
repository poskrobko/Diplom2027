import { Button, Card, Tabs } from '@mantine/core';
import { IconDatabaseExport, IconHeartbeat, IconListCheck, IconRobot, IconUsers } from '@tabler/icons-react';
import { Link, useSearchParams } from 'react-router';
import { PageHeader } from '../../components/PageHeader';
import { useAppConfig } from '../../config/ConfigContext';
import { FEATURE_MODULES } from '../../features/registry';
import { AiLogTab } from './AiLogTab';
import { BackupsTab } from './BackupsTab';
import { CriteriaTab } from './CriteriaTab';
import { SystemTab } from './SystemTab';
import { UsersTab } from './UsersTab';

const TABS = ['users', 'criteria', 'ai-log', 'backups', 'system'] as const;

export function AdminPage() {
  const [params, setParams] = useSearchParams();
  const current = TABS.find((t) => t === params.get('tab')) ?? 'users';
  const { isEnabled } = useAppConfig();
  const extra = FEATURE_MODULES.filter((m) => isEnabled(m.flag)).flatMap((m) => (m.nav ?? []).filter((n) => n.placement === 'admin'));

  return (
    <>
      <PageHeader
        title="Администрирование"
        subtitle="Пользователи и роли, справочник критериев, журнал обращений к ИИ, резервные копии и состояние узлов системы."
        actions={extra.map((n) => (
          <Button key={n.to} component={Link} to={n.to} variant="light">
            {n.label}
          </Button>
        ))}
      />
      <Tabs value={current} onChange={(v) => setParams(v && v !== 'users' ? { tab: v } : {}, { replace: true })} keepMounted={false}>
        <Tabs.List mb="lg">
          <Tabs.Tab value="users" leftSection={<IconUsers size={18} />}>
            Пользователи
          </Tabs.Tab>
          <Tabs.Tab value="criteria" leftSection={<IconListCheck size={18} />}>
            Критерии
          </Tabs.Tab>
          <Tabs.Tab value="ai-log" leftSection={<IconRobot size={18} />}>
            Журнал ИИ
          </Tabs.Tab>
          <Tabs.Tab value="backups" leftSection={<IconDatabaseExport size={18} />}>
            Резервные копии
          </Tabs.Tab>
          <Tabs.Tab value="system" leftSection={<IconHeartbeat size={18} />}>
            Система
          </Tabs.Tab>
        </Tabs.List>
        <Card>
          <Tabs.Panel value="users">
            <UsersTab />
          </Tabs.Panel>
          <Tabs.Panel value="criteria">
            <CriteriaTab />
          </Tabs.Panel>
          <Tabs.Panel value="ai-log">
            <AiLogTab />
          </Tabs.Panel>
          <Tabs.Panel value="backups">
            <BackupsTab />
          </Tabs.Panel>
          <Tabs.Panel value="system">
            <SystemTab />
          </Tabs.Panel>
        </Card>
      </Tabs>
    </>
  );
}
