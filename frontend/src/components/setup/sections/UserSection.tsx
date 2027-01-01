import React from 'react';
import { useConfigure, generateRandomPassword } from '../../../context/ConfigureContext';
import { Input, Button } from '@ury/ui';
import { Plus, Trash2, Eye, EyeOff } from 'lucide-react';
import { SearchableSelect } from '../../common/SearchableSelect';

function UserRow({ user, usersLength, updateUser, deleteUser }: any) {
  const [showPassword, setShowPassword] = React.useState(false);

  return (
    <div
      key={user.id}
      className="py-2 flex flex-col md:flex-row md:items-center gap-3"
    >
      <div className="flex-1 grid grid-cols-1 md:grid-cols-4 gap-3">
        <div>
          <label htmlFor={`user-name-${user.id}`} className="sr-only">
            Nama pengguna
          </label>
          <Input
            id={`user-name-${user.id}`}
            type="text"
            value={user.name}
            onChange={(e: React.ChangeEvent<HTMLInputElement>) => updateUser(user.id, { name: e.target.value })}
            placeholder="Nama lengkap"
            className="w-full text-sm bg-white"
          />
        </div>

        <div>
          <label htmlFor={`user-email-${user.id}`} className="sr-only">
            Alamat email
          </label>
          <Input
            id={`user-email-${user.id}`}
            type="email"
            value={user.email}
            onChange={(e: React.ChangeEvent<HTMLInputElement>) => updateUser(user.id, { email: e.target.value })}
            placeholder="pengguna@contoh.com"
            className="w-full text-sm bg-white"
          />
        </div>

        <div className="relative">
          <label htmlFor={`user-password-${user.id}`} className="sr-only">
            Kata sandi
          </label>
          <Input
            id={`user-password-${user.id}`}
            type={showPassword ? 'text' : 'password'}
            value={user.passwordPlaceholder}
            onChange={(e: React.ChangeEvent<HTMLInputElement>) => updateUser(user.id, { passwordPlaceholder: e.target.value })}
            placeholder="Kata sandi"
            className="w-full text-sm bg-white pr-9"
            autoComplete="new-password"
          />
          <button
            type="button"
            onClick={() => setShowPassword(!showPassword)}
            className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground focus:outline-none"
            title={showPassword ? "Sembunyikan kata sandi" : "Tampilkan kata sandi"}
          >
            {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
          </button>
        </div>

        <div>
          <label htmlFor={`user-role-${user.id}`} className="sr-only">
            Peran
          </label>
          <SearchableSelect
            id={`user-role-${user.id}`}
            value={user.role}
            options={[
              { value: 'URY Cashier', label: 'Kasir' },
              { value: 'URY Captain', label: 'Kapten / pelayan' },
              { value: 'URY Manager', label: 'Manajer restoran' },
            ]}
            onChange={(_, val) => updateUser(user.id, { role: val })}
          />
        </div>
      </div>

      {usersLength > 1 && (
        <Button
          type="button"
          variant="ghost"
          onClick={() => deleteUser(user.id)}
          className="text-red-500 hover:text-red-700 hover:bg-red-50 self-end md:self-center shrink-0 p-2 h-auto"
          title="Hapus pengguna"
          aria-label="Hapus pengguna"
        >
          <Trash2 className="w-4 h-4" />
        </Button>
      )}
    </div>
  );
}

export function UserSection() {
  const { users, addUser, updateUser, deleteUser } = useConfigure();

  const handleAdd = () => {
    addUser({
      name: '',
      email: '',
      passwordPlaceholder: generateRandomPassword(),
      role: 'URY Cashier',
    });
  };

  return (
    <div className="space-y-6">
      <div className="space-y-3">
        {/* Header Row */}
        <div className="hidden md:flex gap-3 px-2 text-xs font-medium text-muted-foreground">
          <div className="flex-1">Nama pengguna</div>
          <div className="flex-1">Alamat email</div>
          <div className="flex-1">Kata sandi</div>
          <div className="flex-1">Peran</div>
          {users.length > 1 && <div className="w-8"></div>}
        </div>

        {users.map((user) => (
          <UserRow
            key={user.id}
            user={user}
            usersLength={users.length}
            updateUser={updateUser}
            deleteUser={deleteUser}
          />
        ))}
      </div>

      <Button
        type="button"
        variant="outline"
        onClick={handleAdd}
        className="w-full py-2.5 border-dashed border-primary text-primary hover:bg-primary/10 flex items-center justify-center gap-2 text-sm font-medium"
      >
        <Plus className="w-4 h-4" />
        Tambah pengguna
      </Button>
    </div>
  );
}
