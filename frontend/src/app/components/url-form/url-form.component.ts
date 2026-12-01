import { Component } from '@angular/core';
import { FormBuilder, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { HttpErrorResponse } from '@angular/common/http';
import { ShortenResponse, UrlService } from '../../services/url.service';
import { LinkHistoryService } from '../../services/link-history.service';
import { ErrorMessageComponent } from '../error-message/error-message.component';
import { UrlResultComponent } from '../url-result/url-result.component';
import { MyLinksComponent } from '../my-links/my-links.component';
import { IconComponent } from '../icon/icon.component';

type ExpiryOption = 'default' | '60' | '1440' | '43200' | 'custom';
type PartKey = 'days' | 'hours' | 'minutes';

interface CustomField {
  key: PartKey;
  label: string;
  singular: string;
  max: number;
  step: number;
  unit: number;
}

const MAX_MINUTES = 365 * 24 * 60;
const clamp = (n: number, min: number, max: number) => Math.min(max, Math.max(min, n));

@Component({
  selector: 'app-url-form',
  standalone: true,
  imports: [
    ReactiveFormsModule,
    ErrorMessageComponent,
    UrlResultComponent,
    MyLinksComponent,
    IconComponent
  ],
  templateUrl: './url-form.component.html',
  styleUrls: ['./url-form.component.scss']
})
export class UrlFormComponent {
  form: FormGroup;
  result: ShortenResponse | null = null;
  error: string | null = null;
  isLoading = false;

  readonly maxMinutes = MAX_MINUTES;
  readonly expiryOptions: { value: ExpiryOption; label: string }[] = [
    { value: '60', label: '1 hora' },
    { value: '1440', label: '1 dia' },
    { value: 'default', label: '7 dias' },
    { value: '43200', label: '30 dias' },
    { value: 'custom', label: 'Personalizado' },
  ];

  customTotal = 90;
  readonly customFields: CustomField[] = [
    { key: 'days', label: 'dias', singular: 'dia', max: 365, step: 1, unit: 1440 },
    { key: 'hours', label: 'horas', singular: 'hora', max: 23, step: 1, unit: 60 },
    { key: 'minutes', label: 'minutos', singular: 'minuto', max: 59, step: 5, unit: 1 },
  ];

  private readonly minimumLoadingTime = 400;

  constructor(
    private fb: FormBuilder,
    private urlService: UrlService,
    private history: LinkHistoryService) {
    this.form = this.fb.group({
      url: ['',
      [
        Validators.required,
        Validators.pattern(/^(https?:\/\/)?([a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}(:\d+)?(\/[a-zA-Z0-9-._~:/?#\[\]@!$&'()*+,;=%]*)?$/)
      ]],
      expiry: ['default' as ExpiryOption],
    });
  }

  get expiry(): ExpiryOption {
    return this.form.get('expiry')!.value;
  }

  get urlInvalid(): boolean {
    const c = this.form.get('url')!;
    return c.invalid && c.touched && !!c.value;
  }

  selectExpiry(option: ExpiryOption) {
    this.form.patchValue({ expiry: option });
  }

  part(key: PartKey): number {
    const t = this.customTotal;
    switch (key) {
      case 'days': return Math.floor(t / 1440);
      case 'hours': return Math.floor((t % 1440) / 60);
      case 'minutes': return t % 60;
    }
  }

  private nextTotal(f: CustomField, dir: 1 | -1): number {
    const size = f.step * f.unit;
    const t = this.customTotal;
    if (f.key !== 'minutes') {
      return t + dir * size;
    }
    return dir > 0 ? Math.floor(t / size) * size + size : Math.ceil(t / size) * size - size;
  }

  canStep(f: CustomField, dir: 1 | -1): boolean {
    const next = this.nextTotal(f, dir);
    return next >= 1 && next <= MAX_MINUTES;
  }

  step(f: CustomField, dir: 1 | -1) {
    if (this.canStep(f, dir)) {
      this.customTotal = this.nextTotal(f, dir);
    }
  }

  setPart(f: CustomField, input: HTMLInputElement) {
    const typed = parseInt(input.value.replace(/\D/g, ''), 10);
    const parts = { days: this.part('days'), hours: this.part('hours'), minutes: this.part('minutes') };
    parts[f.key] = clamp(Number.isNaN(typed) ? 0 : typed, 0, f.max);
    this.customTotal = clamp(parts.days * 1440 + parts.hours * 60 + parts.minutes, 1, MAX_MINUTES);
    input.value = String(this.part(f.key));
  }

  get customDuration(): string {
    const pieces = this.customFields
      .map(f => ({ n: this.part(f.key), f }))
      .filter(p => p.n > 0)
      .map(p => `${p.n} ${p.n === 1 ? p.f.singular : p.f.label}`);
    return pieces.length > 1
      ? `${pieces.slice(0, -1).join(', ')} e ${pieces[pieces.length - 1]}`
      : pieces[0] ?? '';
  }

  get customUntil(): string {
    const until = new Date(Date.now() + this.customTotal * 60_000);
    const date = until.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' });
    const time = until.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
    return `${date} às ${time}`;
  }

  onSubmit() {
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    if (this.isLoading) {
      return;
    }

    const startTime = Date.now();
    this.isLoading = true;
    this.error = null;

    const finalUrl = this.normalizeUrl(this.form.value.url.trim());
    const minutes = this.selectedMinutes();

    this.urlService.shortenUrl(finalUrl, minutes).subscribe({
      next: (res) => {
        this.history.add({ ...res, originalUrl: finalUrl, createdAt: new Date().toISOString() });
        this.afterMinimumTime(startTime, () => {
          this.result = res;
          this.form.get('url')!.reset('');
        });
      },
      error: (err) => this.afterMinimumTime(startTime, () => {
        this.result = null;
        this.error = this.describeError(err);
      }),
    });
  }

  private selectedMinutes(): number | null {
    switch (this.expiry) {
      case 'default':
        return null;
      case 'custom':
        return this.customTotal;
      default:
        return Number(this.expiry);
    }
  }

  private normalizeUrl(rawUrl: string): string {
    if (!rawUrl.startsWith('http://') && !rawUrl.startsWith('https://')) {
      return `http://${rawUrl}`;
    }
    return rawUrl;
  }

  private afterMinimumTime(startTime: number, done: () => void) {
    const remaining = this.minimumLoadingTime - (Date.now() - startTime);
    setTimeout(() => {
      done();
      this.isLoading = false;
    }, Math.max(0, remaining));
  }

  private describeError(err: HttpErrorResponse): string {
    if (err.status === 0) {
      return 'Não foi possível falar com o servidor. Verifique sua conexão e tente de novo.';
    }
    const message: string = err.error?.message ?? '';
    if (err.status === 429) {
      return 'Você criou muitos links em pouco tempo. Espere um pouco e tente de novo.';
    }
    if (message.includes('perigoso')) {
      return 'Esse link foi marcado como perigoso (golpe ou vírus) e não pode ser encurtado.';
    }
    if (message.startsWith('Blocked domain')) {
      return 'Esse site não é permitido aqui.';
    }
    if (message.includes('only http and https')) {
      return 'Só dá para encurtar endereços que começam com http:// ou https://.';
    }
    if (err.status === 400) {
      return 'Esse endereço não parece válido. Confira se digitou certinho.';
    }
    return 'Algo deu errado do nosso lado. Tente de novo em instantes.';
  }
}
